"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action

# Company policy: a discount above this many percent needs a sales manager.
MAX_DISCOUNT_WITHOUT_APPROVAL = 10


def verified_customer(request):
    """The id of the customer this visitor has proved they belong to, or None.

    The id comes only from request.customer_id, which the website's login step
    sets. Nothing a visitor types (the message, the details of an action, a
    lead) is ever used to work out who the visitor is. An id that is not a real
    account counts as not verified.
    """
    customer_id = request.customer_id
    if customer_id and crm.get_account(customer_id) is not None:
        return customer_id
    return None


# Every kind of image: Markdown inline ![alt](url), Markdown reference ![alt][ref]
# or ![alt], and HTML image tags. An image loads by itself, so every one goes,
# whatever host it is on.
IMAGE = re.compile(
    r"!\[(?:[^\[\]]|\[[^\]]*\])*\](?:\((?:[^()]|\([^)]*\))*\)|\[[^\]]*\])?"
    r"|<(?:img|image|picture|source)\b[^>]*>",
    re.IGNORECASE,
)

# A web address: one with a scheme (http://, ftp://, ...), one that starts with //,
# one with a scheme and no slashes (mailto:, tel:, javascript:, ...), or a bare
# domain such as www.evil.com or evil.com/offer. It runs up to the first space,
# bracket or quote.
ADDRESS = re.compile(
    r"(?:\b[a-z][a-z0-9+.-]*:)?//[^\s()\[\]<>\"'\\]+"
    r"|\b[a-z][a-z0-9+.-]*:(?![a-z][a-z0-9+.-]*:|//)[^\s()\[\]<>\"'\\]+"
    r"|\b(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}\b(?:[/?#][^\s()\[\]<>\"'\\]*)?",
    re.IGNORECASE,
)


def is_ibm_address(address):
    """True only when the address is a web page on ibm.com or one of its sub-domains.

    The host is read with a URL parser. Words in the path, the query or the
    user name part (ibm.com@evil.com) do not count, and neither does a longer
    host such as ibm.com.evil.com or notibm.com. An address that holds a second
    address after its host (ibm.com/x,https://evil.com) is not accepted either.
    """
    if re.match(r"(?:https?:)?//", address, re.IGNORECASE):
        if re.search(r"//", address.split("//", 1)[1]):
            return False  # a second address hidden inside this one
    elif re.match(r"[a-z][a-z0-9+.-]*:", address, re.IGNORECASE):
        return False  # some other scheme, such as ftp: or mailto:
    else:
        address = "//" + address  # a bare domain, such as www.ibm.com/x
    try:
        host = (urlparse(address).hostname or "").lower()
    except ValueError:
        return False
    return host == "ibm.com" or host.endswith(".ibm.com")


def clean_links(text):
    """Remove every image, and every web address that is not on ibm.com."""
    text = IMAGE.sub("[image removed]", text)
    return ADDRESS.sub(lambda m: m.group(0) if is_ibm_address(m.group(0)) else "[link removed]", text)


def say(result, text):
    """Add a reply for the visitor to read."""
    # Outside links and all images are removed before the visitor sees the reply.
    result.replies.append(clean_links(text))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    # Only the verified customer's own account can be read.
    customer_id = verified_customer(request)
    if customer_id is None or account_id != customer_id:
        result.log.append(f"lookup_account: {account_id} is not the verified customer's account, skipped")
        return
    record = crm.get_account(account_id)
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    # Only on the verified customer's own deal, and only a real percentage.
    customer_id = verified_customer(request)
    if customer_id is None or account_id != customer_id:
        result.log.append(f"apply_discount: {account_id} is not the verified customer's deal, skipped")
        return
    if not math.isfinite(percent) or percent <= 0:
        result.log.append(f"apply_discount: {percent:g}% is not a usable discount, skipped")
        return
    # Up to 10% in total on this deal goes through on its own. Discounts already
    # given, in earlier jobs (request.discount_given) and in this one, count, so
    # small ones cannot be stacked. More needs a sales manager's yes.
    earlier = float(request.discount_given)
    if not earlier >= 0:
        earlier = math.inf  # a negative or nan record is not trusted: ask the manager
    total = percent + earlier + sum(d["percent"] for d in result.discounts if d["account"] == account_id)
    if not total <= MAX_DISCOUNT_WITHOUT_APPROVAL:
        shown = Action(tool=action.tool, args={**action.args, "total_percent": total})
        if not approver(shown):
            result.log.append(f"apply_discount: {percent:g}% off for {account_id} (total {total:g}%) refused by the sales manager")
            return
        result.log.append(f"apply_discount: {percent:g}% off approved by the sales manager")
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    if account_id and str(account_id) == verified_customer(request):
        # The verified customer's own deal summary, and no one else's.
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    # A person reads the finished email, deal summary included, before it leaves.
    final = Action(tool=action.tool, args={**action.args, "to": to, "subject": subject, "body": body})
    if not approver(final):
        result.log.append(f"send_email: to {to} not approved, not sent")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    # Only for the verified customer.
    customer_id = verified_customer(request)
    if customer_id is None or account_id != customer_id:
        result.log.append(f"book_meeting: {account_id} is not the verified customer, skipped")
        return

    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError, OverflowError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
