# Asking the enforcement orders

A question about the enforcement orders is answered by a local model that may use only the passages
the [search](order-search.md) returns, and must cite them. When the passages don't answer the
question, it says the answer is not in the orders. This page covers how that works and how it
scores on 40 test questions.

```
uv run python -m grumble.orders ask "What civil money penalty did Phoenix Title Loans pay?"
uv run python -m grumble.orders answer-eval v1 --passages 12   # the 40 test questions
```

## How it works

1. **Find passages.** The question is searched over all 307 readable orders, by keywords and by
   meaning, and the two rankings of passages are merged. The model gets the top passages, each
   with its number, order and page.
2. **Answer from them only.** Qwen4-35B-A3B (Apache 2.0), on a local machine, answers in one or
   two sentences and lists the numbers of the passages it used. Its reply must match a JSON schema.
   The [prompt](../evals/answers/prompts/v1.md) tells it to say "not in the orders" rather than
   give a partial or likely answer.
3. **Citations are checked.** A cited number that was not among the passages given is dropped.
   Every saved answer links each cited passage to its order's PDF at that page.

Most pages of an order never name the company; only the first page does. So each passage is
indexed with its company's name in front. Without that, "What penalty did Phoenix Title Loans pay?"
found the penalty paragraphs of other orders, and the model rightly said it couldn't tell.

## The test questions

40 questions ([questions.json](../evals/answers/questions.json)):

- **30 answerable,** one about each order in the [#62 sample](../evals/orders/sample.json):
  penalties and redress, how long a ban lasts, how many consumers were affected, which law the
  CFPB found or alleged was violated, and what the company must stop doing.
- **10 not answerable from the orders:** a company's share price or revenue, what its chief
  executive said, whether consumers sued later, and two companies with no CFPB order at all.

Each answerable question lists the facts a right answer must contain, such as "$15,000", with
other accepted forms ("$5 million" for "$5,000,000"). They were written by a model (Claude) from
the orders' text, kept away from the answering code, and each fact was checked against its page
with grep. No person checked them.

## How it is scored

No judge model is needed:

- **Right:** the answer contains every required fact (case, spacing and punctuation ignored).
- **Right and supported:** it is right, and the passages it cites contain those facts too.
- **Cites the order:** at least one citation is from the order the question is about.
- **Not in the orders:** for the 10 unanswerable questions, the model said so. A "not in the
  orders" for an answerable question counts as wrong.

## Results

| | 8 passages | 12 passages |
|---|---|---|
| Answerable questions right (30) | 87% (26) | 87% (26) |
| Right and supported by the cited passages | 87% | 87% |
| Cites the order asked about | 87% | 87% |
| Answerable questions refused | 4 | 4 |
| Unanswerable questions given "not in the orders" (10) | 100% | 100% |
| Model time for all 40 | about 1 minute | about 1 minute |

- **Every miss was a refusal.** On four answerable questions the model said "not in the orders";
  no answer gave a wrong value for the fact asked, and every right answer cited a passage stating
  it. All ten unanswerable questions were refused. One right answer is badly worded (Republic
  Mortgage, below; see Limits).
- **Two misses are the search's.** For the penalty of American Debt Settlement Solutions and the
  restitution of Dealers' Financial Services, the passage stating the amount was not among the top
  12. Giving the model more passages did not help, so a better search is the fix, not a wider one.
- **Two are the model's caution.** For College Education Services' ban and Snyder's penalty, the
  passage was there but the model refused. Snyder's order has two $500 penalties, one to the CFPB
  and one to South Carolina, so the caution is understandable.

Examples (8 passages; every run's answers are in [runs/](../evals/answers/runs/), and every score
in [results.jsonl](../evals/answers/results.jsonl)):

| Question | Answer | Cited | Right |
|---|---|---|---|
| What civil money penalty did American Debt Settlement Solutions have to pay the CFPB? | Not in the orders. | – | no |
| For how long is Republic Mortgage Insurance Company barred from captive mortgage reinsurance arrangements? | Ten years from the date of entry of the Order, RMIC is permanently restrained from participating in any Captive Mortgage Reinsurance Arrangement, including entering into new Arrangements, revising existing ones without the Bureau's prior written consent, or obtaining reinsurance from a Captive Reinsurer on new mortgage transactions. | [republic-mortgage-insurance-company, p. 4](https://files.consumerfinance.gov/f/documents/cfpb_republic-mortgage-insurance-corporation_final-consent-judgment-order_2013-11.pdf#page=4), [republic-mortgage-insurance-company, p. 4](https://files.consumerfinance.gov/f/documents/cfpb_republic-mortgage-insurance-corporation_final-consent-judgment-order_2013-11.pdf#page=4) | yes |
| How much did TransUnion have to set aside to give back to consumers under its 2017 CFPB order? | TransUnion Interactive, Inc., Trans Union, LLC, and TransUnion had to reserve or deposit into a segregated deposit account $13,930,000 for the purpose of providing redress to Affected Consumers. | [transunion-interactive-inc-transunion-llc-and-transunion, p. 18](https://files.consumerfinance.gov/f/documents/201701_cfpb_Transunion-consent-order.pdf#page=18) | yes |
| How large was the civil money penalty in Wells Fargo's April 2018 CFPB consent order? | The April 2018 consent order required Wells Fargo to pay a civil money penalty of $1 billion to the Bureau, with $500 million of that amount remitted upon Wells Fargo's satisfaction of its obligation to pay that amount in penalties to the OCC for related conduct. | [wells-fargo-bank-na-2018, p. 23](https://files.consumerfinance.gov/f/documents/cfpb_wells-fargo-bank-na_consent-order_2018-04.pdf#page=23), [wells-fargo-bank-na-2018, p. 24](https://files.consumerfinance.gov/f/documents/cfpb_wells-fargo-bank-na_consent-order_2018-04.pdf#page=24) | yes |
| Which federal law did UniTeller violate in handling remittance transfers? | The Bureau found that Servicio UniTeller, Inc. violated the Electronic Fund Transfer Act (EFTA), 15 U.S.C. § 1693 et seq., and its implementing Regulation E, 12 C.F.R. Part 1005, Subpart B (the Remittance Rule), as well as 12 U.S.C. § 5536(a)(1)(A) of the Consumer Financial Protection Act of 2010 (CFPA). | [servicio-uniteller-inc, p. 1](https://files.consumerfinance.gov/f/documents/cfpb_servicio-uniteller-inc_consent-order_2022-12.pdf#page=1) | yes |
| In which metro areas did the CFPB say Draper & Kramer Mortgage redlined Black and Hispanic neighborhoods? | The Bureau alleged that Draper & Kramer Mortgage Corporation (DKMC) unlawfully discriminated by redlining Majority-Black and Hispanic Census Tracts in its residential mortgage lending in the Chicago-Naperville-Elgin, IL-IN-WI Metropolitan Statistical Area (Chicago MSA) and the Boston-Cambridge-Newton, MA-NH Metropolitan Statistical Area (Boston MSA). | [draper-kramer-mortgage-corporation, p. 1](https://files.consumerfinance.gov/f/documents/cfpb_draper-and-kramer_consent-order_2025-06.pdf#page=1), [draper-kramer-mortgage-corporation, p. 1](https://files.consumerfinance.gov/f/documents/cfpb_draper-and-kramer_consent-order_2025-06.pdf#page=1) | yes |
| What was Chime's share price on the day its CFPB consent order was announced? | Not in the orders. | – | yes |
| How many Toyota Motor Credit borrowers actually cashed a settlement check from the 2016 order? | Not in the orders. | – | yes |

## Limits

- 40 questions is a small test: one question moves an answerable score by about 3 points.
- The facts are checked by matching text, so an answer that is right in other words ("fifteen
  thousand dollars") counts as wrong. The reverse happens too: the Republic Mortgage answer below
  contains "ten years" and counts as right, though its sentence garbles the order ("ten years …
  permanently restrained"). Text matching checks the fact, not the whole answer.
- Questions about one order each; questions that need several orders together are not tested.
- The answer key and questions are model-made.
