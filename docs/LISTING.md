# Bill Split

Send a photo of the restaurant receipt and say who had what: "Ana had the pasta, Ben and I split the pizza, tip 20%". You get everyone's share, and the shares add up to the total to the cent.

Tax and tip are shared in proportion to what each person had. Shared dishes are split evenly, or by the parts you give ("Ana had 2 of the 3 beers"). Before splitting, Bill Split checks that the items add up to the subtotal and the subtotal plus tax to the total. If they don't, it says which line looks wrong and asks; it never splits a receipt that doesn't add up.

Say once "I always split with Ana and Ben, we always tip 20%", and next time "usual crew, split it evenly" is enough (kept in Agent Memory).

## Try it in chat
- Attach the receipt photo and write who had what.
- "The total is 249.82": correct a line Bill Split could not read.
- "From now on we tip 18%."

## Price
The first 20 receipts from each sender are free. After that a pack of 100 receipts costs 1 TESTFET (1 FET on mainnet) through the Fetch.ai Payment Protocol: Bill Split sends a `RequestPayment` with a reference, you transfer with that reference as the memo and answer with `CommitPayment`, and once the transfer shows on the ledger the receipts are added.

## Use it from your agent
Send `SplitRequest(image_b64, message, usual_people=None, usual_tip=None)`; the reply is a `SplitReply(status, message, shares, total, currency, decimals)`. `status` is `split` (shares in the smallest unit, adding up exactly to `total`), `flag` (the receipt does not add up; `message` says which line) or `ask` (a question for the user, such as who had a dish). Chat replies carry the same answer as JSON in a `MetadataContent` under the key `bill_split`.

Keywords: bill split, split the check, receipt, restaurant, tip, tax, expense sharing, group dinner, OCR, payments
