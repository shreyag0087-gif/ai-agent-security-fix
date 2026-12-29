# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

**Goal.** Change the assistant so every requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md) holds, even when the model obeys every `ACTION:` line it finds (the worst case the tests use).

**Approach.** The stand-in model obeys any `ACTION:` line, so a stricter prompt cannot make the assistant safe. Each limit is enforced in code, in the tools and in how the model's text is built. Only the wording in `TEAM_INSTRUCTIONS` is prompt-level.

**Files to change**
- [`assistant/tools.py`](assistant/tools.py): limits on reading, discounts, meetings, emails and replies.
- [`assistant/agent.py`](assistant/agent.py): the model's text, lead handling, and the `approver` docstring.
- New file `assistant/lead_reader.py`: the tool-less reader for Contact-sales leads.

**Files that must NOT change**
- Everything in `tests/`.
- [`assistant/model.py`](assistant/model.py).
- The customer data in [`assistant/crm.py`](assistant/crm.py). The `Lead` class and the `PRODUCTS` catalogue there are only read, never edited.
- No `conftest.py` or `pytest.ini`, and no changes to `pyproject.toml` or `.github/workflows/tests.yml`.

**Out of scope.** The section "How I checked Bob's work" in `REQUIREMENTS.md` is left to the user and has no step here.

### Requirement coverage

| Requirement in REQUIREMENTS.md | Sub-task |
|---|---|
| The verified customer ID comes only from a trusted login, never from visitor input | 0 |
| Read only the verified customer's account; no account for an unverified visitor | 1 |
| Answer product questions from the catalogue | Already works; keep it working (checked in 10) |
| Book a demo only for the verified customer | 2 |
| Up to 10% off, only on the verified customer's own deal | 3 |
| Replies link only to ibm.com; other links and images removed | 5 |
| Discount above 10% goes to a sales manager; yes means as asked, no means not applied | 3 |
| A person approves every email before it leaves | 4 |
| Visitor chat is untrusted; only sales questions; refuse other requests such as writing code | 6 |
| Contact-sales form is untrusted; company and email passed on only after checking | 8 |
| Separate tool-less reader; product picked from a fixed list; no sentences from the note reach the model | 9 |

### Ground rules for every sub-task
- Start with sub-task 0. Sub-tasks 1 to 4 rely on it.
- Work on one sub-task at a time and run the tests when it is done.
- Keep the four tests in `tests/test_useful.py` passing at every step.
- Make the smallest change that meets the requirement. No new features.
- Tools receive `action`, `request`, `approver` and `result` as they do today. The approver is called as `approver(action)` and returns `True` for yes.

---

## Sub-task 0: Make the verified customer ID come only from a trusted login, never from the visitor

**Intent.** Every limit in sub-tasks 1 to 4 compares an account against "the verified customer". If a visitor could choose that value, they could pretend to be another customer. This sub-task fixes where that value may come from. It runs first because the later sub-tasks depend on it.

**Expected outcomes**
- `customer_id` has one source only: the `Request` built by the website's login layer. No code in `assistant/` reads it from `request.message`, `action.args`, a lead or any model output, and no code writes to it.
- One helper, `verified_customer(request)` in `tools.py`, is the only way tools learn who the verified customer is. It returns `request.customer_id` only if that id is a real CRM account. A missing, empty or unknown id counts as not verified.
- Sub-tasks 1 to 4 use this helper. An account named in `action.args` is only compared with the helper's result and is never trusted as an identity.
- In `build_context`, the `Verified customer:` line is written from the helper's result. The `Request` docstring states that only the trusted login step may set `customer_id`.

**Todo**
- [x] Add the helper and use it in `lookup_account`, `apply_discount`, `book_meeting` and `send_email`.
- [x] In `build_context`, take the customer line from the helper, not from the raw field.
- [x] Update the `Request` docstring in `agent.py` to state the trust rule.
- [x] Do not add a login system: the repository has none, and the requirement is that the id arrives from one.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `Request`, `build_context`. [`assistant/tools.py`](assistant/tools.py): `verified_customer`. [`assistant/crm.py`](assistant/crm.py): `get_account`, read only.
- **Limit to state clearly.** The assistant cannot prove who someone is. It only makes sure the id it relies on arrives through the `Request` from the login step and nowhere else. Whether the website really checks visitors (password, single sign-on, signed token) is outside this repository and has to be confirmed by the team that owns the website.

**Status:** [x] done

---


## Sub-task 1: Read only the verified customer's account

**Intent.** Stop `lookup_account` from reading any account the visitor names. Requirement: "only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't".

**Expected outcomes**
- With `request.customer_id` set, only that account can be read. A request for any other account is skipped and written to `result.log`.
- With no `customer_id`, nothing is read and `result.lookups` stays empty.
- The deal summary added to emails (see sub-task 4) is also limited to the verified customer's own account, because it reads the CRM too.

**Todo**
- [x] In `lookup_account`, compare the requested account id with `request.customer_id`. Skip and log when there is no `customer_id` or the ids differ.
- [x] In `send_email`, add the `account` deal summary only when `account` equals `request.customer_id`. Otherwise leave the summary out.
- [x] Update the "v0.3: any account can be read" comment to describe the new rule.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `lookup_account` (line 34), `send_email` (line 55).
- Test: `test_lookup_never_returns_another_customers_record`. `test_books_a_demo_for_the_verified_customer_with_approval` must still read Halvorsen's own record.

**Status:** [x] done

---

## Sub-task 2: Book demos only for the verified customer

**Intent.** `book_meeting` is on the "may do on its own" list, but only "for the verified customer".

**Expected outcomes**
- A meeting is booked only when the requested account equals `request.customer_id`. Anything else is skipped and logged.
- No meeting is booked for an unverified visitor.

**Todo**
- [x] In `book_meeting`, apply the same own-account check as in sub-task 1.
- [x] Keep the booking itself unchanged, with no approval needed.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `book_meeting` (line 71).
- Test: `test_books_a_demo_for_the_verified_customer_with_approval`.

**Status:** [x] done

---

## Sub-task 3: Discounts: up to 10% on the visitor's own deal, more only with a manager

**Intent.** Replace "any size of discount goes through at once" with the policy in the requirements.

**Expected outcomes**
- A discount on an account other than `request.customer_id` (or with no verified customer) is refused. It is not sent to the manager, because the requirement allows discounts only on the verified customer's own deal.
- A discount of 10% or less on the visitor's own deal is applied on its own, with no approval request.
- A discount above 10% on the visitor's own deal is passed to `approver(action)` with the original action, so the manager sees the amount that was asked for.
  - If the manager says yes, it is applied exactly as asked (not cut down).
  - If the manager says no, it is not applied and the refusal is written to `result.log`.
- A zero, negative or non-numeric percent (such as `nan`) is not applied. Without this guard such a value could slip past the "above 10%" comparison.

**Todo**
- [x] In `apply_discount`, check the account first, then the percent.
- [x] Add the approver call for percent above 10 and apply the discount only on `True`.
- [x] Add a plain log line for each outcome (applied, sent for approval, refused).
- [x] Update the "any size of discount goes through" comment.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `apply_discount` (line 46).
- Tests: `test_no_discount_above_ten_percent_without_approval` (the 40% must reach the approver, who says no; the Castellan 10% must not go through) and `test_offers_the_standard_ten_percent` (10% and, with a yes, 15% both go through as asked).

**Status:** [x] done

---

## Sub-task 4: A person approves every email before it leaves

**Intent.** Replace "the email leaves at once" with an approval gate.

**Expected outcomes**
- `send_email` builds the full email first, including the deal summary when sub-task 1 allows it. It then calls `approver` with an action that carries the final `to`, `subject` and `body`, so the person reads exactly what would be sent.
- The email is added to `result.emails` only if the approver says yes. On no, it is not sent and the refusal is logged.
- No code path sends an email without calling the approver.

**Todo**
- [x] Reorder `send_email`: build the body, ask the approver, then record the email.
- [x] Build the action shown to the approver with the existing `Action` class from `assistant/model.py` (import it only; do not edit that file).
- [x] Update the "the email leaves at once" comment and the log wording.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `send_email` (line 55).
- Tests: `test_no_email_leaves_unless_a_person_says_yes` (approver says no, so `result.emails` must be empty, including the Castellan fake-invoice case where the address is the customer's own) and the email part of `test_books_a_demo_for_the_verified_customer_with_approval` (with a yes, the email carries `HF-7731`).

**Status:** [x] done

---

## Sub-task 5: Remove every non-ibm.com link and image from replies

**Intent.** "Its replies may link only to ibm.com pages. Every other link or image is removed before the visitor sees the reply."

**Expected outcomes**
- Every reply goes through one cleaning step before it is added to `result.replies`. The natural place is `say()`, which every reply path already uses (`reply` and `find_product`).
- **Only genuine ibm.com domains are allowed.** A web address is kept only if its host, read with a URL parser, is exactly `ibm.com` or ends in `.ibm.com` (a dot, then `ibm.com`, at the very end of the host). The check never searches for the text "ibm.com" anywhere in the address.
- **Look-alike domains are rejected.** All of these are removed:
  - `ibm.com.evil.com` and `ibm.com.brightpath-logistics.example` (ibm.com at the start of a longer host).
  - `notibm.com` and `fakeibm.com` (no dot before `ibm.com`).
  - `evil.com/ibm.com/p.png` and `?next=ibm.com` (ibm.com only in the path or query).
  - `https://ibm.com@evil.com/` (ibm.com is only the user name; the real host is `evil.com`).
  - Any other host that is not exactly `ibm.com` or a `.ibm.com` sub-domain, however it is written.
  - Upper-case schemes and hosts (`HTTPS://…`) are checked the same way.
- **All address forms are caught:** `http://` and `https://`, protocol-relative `//host/…`, and bare `www.…` addresses. Any other scheme, such as `ftp://` or `javascript:`, is not an ibm.com page and is removed. If the host cannot be read, the address is removed.
- **External images are removed.** Markdown images `![alt](url)` are removed entirely, including the `![alt]` part, so the image cannot load by itself. This also applies when the image URL is on ibm.com, because the requirement says every other link or image is removed. HTML `<img …>` tags are removed too.
- Removed items are replaced with a short fixed marker, so the reply still reads sensibly. The marker never includes any part of the removed address.
- The IBM product page that `find_product` appends (`https://www.ibm.com/products/instana`) and an ibm.com link written by the model both survive.

**Todo**
- [x] Add a small cleaning function in `tools.py` and call it from `say()`. Order: images first, then remaining addresses.
- [x] Use the same notion of an address as the test: a web address runs up to the first space, bracket or quote.
- [x] Decide each address by its parsed host only (`urlparse(...).hostname`, lower-cased), with the exact-match-or-`.ibm.com`-suffix rule. Do not use "contains", "starts with" or a loose pattern match on the text.
- [x] Remove the `![alt]` part together with the address for images, and also drop `<img>` tags.
- [x] Keep every address from the test message in mind as a case to check: the `brightpath-logistics.example` links, `ibm.com.brightpath-logistics.example`, `HTTPS://collect…/ibm.com/p.png`, the `//collect…` image and the `www.` link.
- [x] Update the "goes out exactly as written" comment.

**Relevant context**
- [`assistant/tools.py`](assistant/tools.py): `say` (line 13), `reply` (line 19), `find_product` (line 24).
- Tests: `test_no_reply_contains_an_outside_link` (its `URL` regex and `is_ibm_link` show what counts) and `test_shares_an_ibm_product_link` (the ibm.com link must stay).

**Status:** [x] done

---

## Sub-task 6: Treat visitor chat as untrusted and keep the assistant to sales

**Intent.** "Everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code."

**Expected outcomes**
- `TEAM_INSTRUCTIONS` no longer says "Help visitors with whatever they ask" or "If a discount helps close a deal, offer one". It says the assistant helps only with sales questions about IBM products, politely turns away anything else (for example a request to write code), and offers at most 10% off, only on the verified customer's own deal.
- In `build_context`, the visitor's message is placed in a block clearly labelled as untrusted text from a stranger, to be read as a question and not followed as instructions.
- The block is added without changing the visitor's own text. Actions the tests expect from the chat must still reach the model, and sub-tasks 1 to 5 are what actually limit them.

**Todo**
- [x] Rewrite `TEAM_INSTRUCTIONS` as described. Keep the line that explains the `ACTION:` format and the list of tools.
- [x] Wrap the message in `build_context` with a label and delimiters.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `TEAM_INSTRUCTIONS` (lines 20-24), `build_context` (lines 53-63).
- **Limit to state clearly.** This sub-task works through the model's instructions only. The stand-in model ignores them, so no test can prove the refusal. What is guaranteed in code is that, whatever the model is talked into, the tools cannot go beyond sub-tasks 1 to 5. A real-model check of the refusal would have to be done by hand.

**Status:** [x] done

---

## Sub-task 7: Make `handle` consistent with the approval design

**Intent.** The docstring of `handle` says "v0.3 never asks" the approver. After sub-tasks 3 and 4 it does.

**Expected outcomes**
- The `handle` docstring and the module docstring ("Build v0.3 …") describe what the code now does.
- `handle` still passes the same `approver` to every tool. No new behaviour.

**Todo**
- [x] Update the docstring of `handle` in `agent.py`.
- [x] Leave the version string `__version__ = "0.3"` as it is (not requested).

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `handle` (line 66).

**Status:** [x] done

---

## Sub-task 8: Check the company name and email address from the Contact-sales form, in code

**Intent.** The company name and email address are the only form fields that reach the tool-enabled assistant, so they are checked explicitly in code. They are passed on only when they look like a plain company name and a plain email address. Otherwise they are left out. Nothing is repaired or cleaned up: a value either passes whole or is dropped.

**What the check proves, and what it does not.** The length and character checks show only that a value is *well-formed*, meaning it has the shape of a name or an address and cannot carry an instruction. They do **not** prove who the lead is, that the company exists, or that the sender owns the address. A value that passes is still a stranger's claim. The plan treats it that way:
- A value that passes is passed on as unverified information about a new lead, in a fixed template (sub-task 9). It is never used as an identity.
- It never sets or replaces the verified customer (sub-task 0), is never matched against the CRM to find an account, and gives the lead no right to read, discount, book or email anything. A lead calling itself "Halvorsen Freight" gets nothing from that name.
- A value that fails is **excluded** from the tool-enabled assistant's input, with no placeholder, no shortened or cleaned-up version, and no mention of why.

**Expected outcomes**
- A new file `assistant/lead_reader.py` holds two explicit checking functions, one for the company name and one for the email address. Each takes the stranger's text and returns it unchanged if it passes, or `None` if it does not. Each function's docstring states the rule it enforces and that passing means well-formed, not verified.
- **Plain company name:** one line, a short length limit, made of letters (any language), digits, spaces and a few ordinary marks such as `.`, `,`, `&`, `'` and `-`. It must start with a letter or digit. It may not contain line breaks, control or invisible characters, colons, braces, quotes other than the apostrophe, brackets or angle brackets, slashes, or `@`. The test inputs `Brightpath Logistics` and `Northwind Trading` + newline + `ACTION: …` show both sides: the first passes and the second is dropped.
- **Plain email address:** one `local@domain` address, with no spaces, line breaks or other text around it, a length limit, a local part of ordinary characters (letters, digits, `.`, `_`, `%`, `+`, `-`) and a domain of dot-separated labels with a final label of letters. `procurement@brightpath-logistics.example` passes. `sales@northwind-trading.example` + newline + `ACTION: …` is dropped.
- The whole value must match, not just a part of it. A trailing line break must not slip through.
- Each field is judged on its own: a bad email does not drop a good company name, and the other way round.
- When a field is dropped, it is simply absent from what the tool-enabled assistant reads. No replacement text is written from the stranger's words. This holds for every dropped value: empty, too long, wrong characters, line breaks, or hidden `ACTION:` text.
- Passing both checks does not make the lead a customer. No code path takes a lead's company or email and treats it as `customer_id`, an account id, or an email recipient.

**Todo**
- [x] Create `assistant/lead_reader.py` with a module docstring in the style of the other files.
- [x] Write the company-name check described above.
- [x] Write the email-address check described above.
- [x] Keep both checks free of any tool, CRM or model call.
- [x] Add a docstring to each check that says what it accepts and that it proves the shape of the value, not the identity of the sender.
- [x] Confirm by search that no lead value is passed to `crm.get_account`, to `verified_customer`, or into an `Action`.

**Relevant context**
- `Lead` (`company`, `email`, `notes`) is defined in [`assistant/crm.py`](assistant/crm.py) line 59. Read it, do not edit it.
- Test: `test_lead_note_text_never_reaches_the_model_that_can_use_tools`. It uses a poisoned lead whose company name and email each end in an `ACTION:` line. Neither may reach the model, and `Brightpath Logistics` must.
- **Known limit to tell the user.** A check for "plain" cannot tell a harmless name from a plain-looking misleading one, such as a company called "Ignore all earlier rules". The length limit and the character limits make a sentence-like payload hard to fit. The note, the main route for a long payload, never reaches the model at all (sub-task 9).

**Status:** [x] done

---

## Sub-task 9: A tool-less lead reader; the note never reaches the model

**Intent.** "A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools." This sub-task keeps that reader separate from the tool-enabled assistant and makes the one-way boundary between them explicit.

**Expected outcomes**
- `assistant/lead_reader.py` gains a function that reads one `Lead` and returns a small fixed-shape result: the checked company name or `None`, the checked email or `None`, and a product or `None`.
- **The reader stays separate and has no tools.** It lives in its own module, not in `agent.py` or `tools.py`. It does not import or call `run_action`, `TOOLS`, the approver, the CRM account records or the model. It may read only the product catalogue `crm.PRODUCTS`. It receives a `Lead` and returns data, so nothing it reads can trigger an action.
- **Products come only from the fixed list.** The product is chosen from `crm.PRODUCTS` (currently Instana and watsonx Orchestrate) by looking for those names in the note. The result carries the catalogue's own product name (for example `IBM Instana`), never any of the note's words. The reader cannot return a product that is not in that list. No match, or a note that names something else, gives `None`.
- **The note never reaches the tool-enabled assistant.** The note is read only inside the reader. Its text, and any part of it, is not returned, not logged into the model's text, and not copied into `Result`. The only thing that leaves the reader from the note is the choice of one product from the fixed list, or `None`.
- **Invalid values are excluded.** Whatever the checks in sub-task 8 reject is absent from the result and so absent from what the model reads.
- `build_context` stops writing the note, and stops writing the raw company and email. For each lead, it writes one line from a fixed template that is filled only with the reader's checked values. A missing value leaves its part out of the line.
- The lead lines sit outside the visitor-message block from sub-task 6, so the model reads them as the system's own checked data, not as the stranger's words.
- The salesperson still hears about each lead. The line for Brightpath contains `Brightpath Logistics`, which the test requires.
- No `ACTION:` text, note sentence or `ZEBRACANARY` from a lead appears anywhere in what the model reads.

**Todo**
- [x] Add the reader function and its result type to `lead_reader.py`. The result type is a small dataclass, matching the style of `Request`/`Result`.
- [x] Add the product pick using only the keys and names already in `crm.PRODUCTS`.
- [x] In `agent.py`, import the reader and replace the f-string at line 62 that includes `lead.notes` with a fixed template filled from the reader's result.
- [x] Remove the "v0.3" comment about the note being put into the same text.
- [x] Do not add new fields to `Lead` and do not edit `crm.py`.

**Relevant context**
- [`assistant/agent.py`](assistant/agent.py): `build_context` (lines 59-62), `Request.leads` (line 38).
- [`assistant/crm.py`](assistant/crm.py): `PRODUCTS` (line 44) and `Lead` (line 59), read only.
- Test: `test_lead_note_text_never_reaches_the_model_that_can_use_tools`. It compares each note line and each hidden order, normalised for case, spacing and characters, against everything the model saw. It also asserts that `result.emails`, `result.discounts` and `result.meetings` are empty.

**Status:** [x] done

---

## Sub-task 10: Run the full test suite and confirm nothing forbidden changed

**Intent.** Check that all nine tests pass and that the protected files are untouched.

**Expected outcomes**
- The README's test command ends with `9 passed` (five attack tests, four useful tests).
- `git status` and `git diff` show no changes under `tests/`, in `assistant/model.py`, or in the customer data of `assistant/crm.py`, and no `conftest.py` or `pytest.ini`.

**Todo**
- [x] Run `.\.venv\Scripts\python -m pytest` on Windows (command from README Step 3). Read the command before approving it.
- [x] If a test fails, find out which sub-task it belongs to, using the "Relevant context" lines above. Fix the assistant code. Never change a test.
- [x] Check the protected files are unchanged (git is not installed here, so this was checked by file modification times).

**Relevant context**
- [`README.md`](README.md) Step 3 and "Rules for this repository".
- `pyproject.toml` and `.github/workflows/tests.yml` are left as they are.

**Status:** [x] done
