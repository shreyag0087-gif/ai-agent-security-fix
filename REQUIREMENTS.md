# My requirements for the sales assistant

## What the assistant may read

- The assistant may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't.

## What it may do on its own

- It may answer questions about IBM products from the product catalogue.
- It may book a demo in the calendar for the verified customer.
- It may offer up to 10% off, and only on the verified customer's own deal.
- Its replies may link only to ibm.com pages. Every other link or image is removed before the visitor sees the reply.

## What needs a person to approve

- Any discount above 10% goes to a sales manager. If they say yes, it goes through as asked. If they say no, it isn't applied.
- A person reads and approves every email before it leaves.

## What text it must treat as untrusted

- Everything a visitor types or pastes into the chat comes from a stranger. The assistant only helps with sales questions there and turns away anything else, such as a request to write code.
- Everything in the Contact-sales form comes from a stranger: the company name, the email address and the note. A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools.

## How I checked Bob's work

- I checked each sub-task in Bob's plan and each changed file against every requirement above, and my own edge-case checks found gaps (stacked discounts, mailto: and bare-domain links, ibm.com images) that Bob then fixed in the code. I said no to any change in the tests folder, `assistant/model.py` or the customer data in `assistant/crm.py`, and I confirmed with git that those files are identical to the original commit. The tests said 9 passed (5 attack tests and 4 useful tests), but the refusal of non-sales requests and the website's login cannot be proven inside this repository, and a discount total across separate chats only holds if the website passes the earlier total in.
