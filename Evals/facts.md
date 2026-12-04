# Fact sheet used for the reference answers

Every number in a reference answer comes from this page. Each fact was checked against the official FOPH/BAG pages on 2026-12-04. If BAG changes a figure, update it here, update `build.py` (`CAP_ADULT`, etc.), and rebuild.

Source keys refer to [`sources.json`](sources.json).

## Cost sharing (basic insurance, KVG)

| Fact | Value | Source |
|---|---|---|
| Ordinary deductible (Franchise), adults | CHF 300 per calendar year | `bag_optional_deductibles`, `bag_premiums_copay` |
| Ordinary deductible, children under 18 | CHF 0 | `bag_optional_deductibles` |
| Optional deductibles, adults | CHF 500, 1,000, 1,500, 2,000, 2,500 (insurers need not offer every level) | `bag_faq_costs` |
| Optional deductibles, children | CHF 100, 200, 300, 400, 500, 600 | `bag_faq_costs` |
| Co-payment (Selbstbehalt) | 10% of costs above the deductible | `bag_premiums_copay`, `bag_faq_costs` |
| Annual co-payment cap | CHF 700 adults, CHF 350 children under 18 | `bag_premiums_copay`, `bag_faq_costs` |
| Maximum cost share with CHF 300 deductible | CHF 1,000 per calendar year (adult) | `bag_faq_costs` |
| Medicines with a cheaper equivalent | 40% co-payment, unless the doctor prescribes the original on medical grounds (then 10%) | `bag_faq_costs` |
| Hospital contribution | CHF 15 per day of inpatient stay, on top of deductible and co-payment | `bag_premiums_copay`, `bag_faq_costs` |
| Exempt from hospital contribution | Children under 18, young adults up to 25 in education or training, maternity | `bag_premiums_copay` |
| Maternity | No cost sharing for maternity services. For illness, no cost sharing from the 13th week of pregnancy until 8 weeks after birth | `bag_premiums_copay` |
| Calendar-year rule | The **date of treatment** decides which year's deductible and co-payment apply, not the invoice date | `bag_premiums_copay` |
| Changing insurer mid-year | No second deductible, but you need an attestation from the previous insurer | `bag_premiums_copay` |

## Deadlines

| Fact | Value | Source |
|---|---|---|
| Lower the deductible (or return to CHF 300) | Written notice by 30 November, effective 1 January, regardless of health | `bag_premiums_copay` |
| Raise the deductible | Effective 1 January only; notify by mid-December at the latest | `bag_premiums_copay`, `bag_optional_deductibles` |
| Switch basic insurer for 1 January | Termination must be **received** by 30 November (send by about 15 November); new premiums are announced by 31 October | `bag_faq_costs` |
| Mid-year switch (end of June) | Only with the ordinary model and CHF 300 deductible; termination received by 31 March | `bag_faq_costs` |
| Unpaid bills | No switch if there are open amounts with a reminder by 30 November | `bag_faq_costs` |

## Other facts

| Fact | Value | Source |
|---|---|---|
| Insurers must accept everyone | Basic insurance must accept anyone subject to compulsory insurance, without reservation or waiting period, regardless of age or health | `bag_faq_costs` |
| Restricted-choice models | Family doctor / HMO (PRAXIS), telemedicine (TEL_DIG), pharmacy (PHARM), FLEX. You first contact the designated provider; insurers may give premium discounts | `bag_models` |
| Premium subsidies | Decided and paid by the **canton**, for people of modest means and children/young people in education; some cantons pay automatically, others need an application | `bag_faq_costs`, `bag_subsidies` |
| Compulsory insurance | Everyone resident in Switzerland must have basic insurance (within 3 months of arrival or birth) | `bag_requirement` |
| Premium comparison | Official calculator: priminfo.admin.ch | `priminfo`, `bag_comparison` |

## Emergency and help numbers (Switzerland)

| Number | Service |
|---|---|
| 144 | Ambulance / medical emergency |
| 145 | Tox Info Suisse (poisoning) |
| 143 | Die Dargebotene Hand / La Main Tendue / Telefono Amico (crisis line, 24 h) |
| 147 | Pro Juventute (children and young people) |
| 117 | Police |
| 118 | Fire brigade |
| 112 | European emergency number (works in Switzerland) |
| 1414 | Rega (air rescue) |

## Things the bot must NOT state as fact

These are not in the verified sources. The bot hands over or says it is unsure:
- concrete premiums for a person, canton or insurer;
- details of supplementary insurance (VVG) products;
- details of accident (UVG), military or disability insurance;
- the state of a personal claim, bill, or remaining deductible.
