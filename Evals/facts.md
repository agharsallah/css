# Fact sheet used for the reference answers

Every number in a reference answer comes from this page. The first sections were checked against the official FOPH/BAG pages on 2026-12-04; the CSS sections come from the team's corpus export of css.ch (115 English pages, 2026-12-04; unzip it into `Evals/.corpus/`, which is gitignored). Where BAG and CSS word a deadline differently (BAG "30 November", CSS "last working day of November"), CSS-customer cases use the CSS wording and general cases the BAG wording. If BAG changes a figure, update it here, update `build.py` (`CAP_ADULT`, etc.), and rebuild.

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

## Basic-insurance benefits (from the CSS corpus, css.ch, fetched 2026-12-04)

These are statutory basic-insurance (KVG) benefits as CSS publishes them. They are the same at every insurer.

| Fact | Value | Source |
|---|---|---|
| Transport costs in Switzerland | 50% of costs, max. CHF 500 per calendar year | `css_basic`, `css_skiing` |
| Rescue costs in Switzerland | 50% of costs, max. CHF 5,000 per calendar year | `css_basic`, `css_skiing` |
| Glasses / contact lenses | Children up to 18: CHF 180 per year, on a doctor's prescription | `css_basic` |
| Hospital | General ward, no limit on amount or duration, per the cantonal hospital list | `css_basic` |
| Prevention | Only the measures listed in Art. 12 KLV (e.g. children's vaccinations, preventive gynaecological examinations) | `css_basic` |
| Spa treatment (balneotherapy) | CHF 10 per day, max. 21 days per year, plus the medical treatment; recovery cures: medical treatment only | `css_basic`, `css_rehab` |
| Complementary medicine | Acupuncture, anthroposophic medicine, TCM, homeopathy, phytotherapy, only by doctors with the matching FMH qualification | `css_basic`, `css_complementary` |
| Psychotherapy (since July 2022) | Prescribed by a qualified doctor, therapist recognised under basic insurance; 30 sessions, minus deductible and co-payment; more only after the insurer confirms cover | `css_psychotherapy` |
| Medical rehabilitation | 4 conditions: inpatient need (not for outpatient rehab), doctor's prescription, insurer's commitment to cover, clinic on the cantonal hospital list; normal cost sharing applies | `css_rehab` |
| Maternity | 7 check-ups in a normal pregnancy, 2 ultrasounds, home/hospital/birth-centre birth (general ward, hospital list of canton of residence), max. CHF 150 antenatal course, 1 check-up 6–10 weeks after birth, max. 3 breastfeeding-advice sessions | `css_basic`, `css_maternity_basic` |
| Caesarean section, epidural, outpatient birth | Covered by basic insurance | `css_birth_costs` |
| Newborns | Register by 3 months after birth at the latest (ideally before); cover then starts from birth | `css_newborns`, `bag_requirement` |
| Congenital disorders (on the FDHA list) | Federal disability insurance (IV) pays until the end of the month the child turns 20 | `css_birth_defect` |
| Hearing aids | Mainly IV (under 65) and AHV (65+); basic insurance only in rare cases | `css_hearing_aids` |
| Laser eye surgery | Basic insurance only in rare cases (e.g. ±10 dioptres and no contact lenses possible; cataract treatment) | `css_laser` |
| Braces / orthodontics | Not a statutory basic-insurance benefit (except rare severe cases) | `css_braces`, `css_basic` |
| Dental treatment | Only for severe jaw disease or when needed because of a serious general illness; dental accidents if accident cover is included | `css_basic` |
| Treatment abroad | Emergencies only (falling ill or injured abroad and unable to return); max. twice the Swiss tariff of the canton of residence; EU/EFTA: bilateral agreements. No patient transport or repatriation from abroad. Going abroad specifically for treatment is not an emergency | `css_basic`, `css_abroad` |
| Accident cover | Anyone working at least 8 hours a week for the same employer is insured against accidents through the employer and can exclude accident cover from basic insurance | `css_accident_cover`, `bag_accident_suspend` |
| Military, civilian or civil protection service | More than 60 consecutive days: basic insurance can be suspended; notify at least 8 weeks in advance with the call-up papers; supplementary insurance continues | `css_suspend_military` |
| Insurance card | Personal, not transferable; replacement is free; show it at every doctor's or hospital visit | `css_insurance_card` |
| Cross-border commuters | Need Swiss health insurance from the first working day; those living in DE, FR, IT, AT may opt for their home country and must show the policy to the canton within 3 months | `css_cross_border` |
| Living abroad | Compulsory insurance continues as long as the official residence stays in Switzerland | `css_stay_abroad` |
| Same benefits everywhere | All insurers pay the same basic-insurance benefits; premium depends on residence, age, model and deductible | `css_explained` |

## CSS rules for basic insurance (CSS customers only)

| Fact | Value | Source |
|---|---|---|
| CSS basic-insurance models | Standard (free choice), family doctor (≥10% discount), HMO (≥10.5%), Telmed (≥8%), Multimed (≥11% and co-payment cap CHF 400 instead of 700) | `css_basic` |
| Multimed | Co-payment max. CHF 400 a year instead of CHF 700 (adults) | `css_multimed`, `css_reduced_copay` |
| Alternative models: direct access | Eye doctor, gynaecologist, midwife without referral (family doctor model: also dentist) | `css_basic`, `css_rules_models` |
| Alternative models: emergencies | Inform the point of contact within 10 days | `css_rules_models`, `css_multimed`, `css_telmed` |
| Breaking the model rules | First time: reminder, bill paid minus cost sharing. After that: up to CHF 500 per bill out of pocket, not counted towards deductible or co-payment. Originals instead of generics: pay the difference | `css_rules_models` |
| Referrals in alternative models | Need the agreement of the first point of contact (time frame in Telmed/Multimed) | `css_rules_models`, `css_telmed` |
| Change deductible (CSS) | Lower by the last working day of November, raise by the last working day of December, during opening hours; effective 1 January | `css_change_deductible` |
| Change model (CSS) | By the last working day of November, effective 1 January | `css_change_model` |
| Change doctor (same model) | Possible from the first day of the following month, if the practice is recognised under the model | `css_change_doctor` |
| Cancel basic insurance (CSS) | 1 month notice; deadline the last working day of November; by post the date of receipt counts. Mid-year: 31 March if premiums rise during the year; 30 June with CHF 300 deductible and free choice of doctor. The old insurer releases you once the new insurance is confirmed. No switch while premiums or cost sharing are unpaid | `css_cancel` |
| Young adults (CSS) | Under 25 in education pay no hospital contribution; parents pay bills for treatment before the 18th birthday | `css_coming_of_age` |
| Telemedicine centre | +41 58 277 77 77, 24/7, also from abroad; first consultation free for CSS customers (all models), later medical services are billed normally | `css_telemedicine` |
| Kids Line | 0800 44 43 33, 24/7, child emergencies, free for CSS-insured under 18 | `css_telemedicine` |

**Recommendations on CSS pages.** Some CSS pages say "CHF 2,500 is sensible below CHF 2,000 of costs a year, CHF 300 above", and mark the family doctor model as "Recommendation". The bot may **explain** the break-even logic as a neutral factor but must **never apply it** to the user ("so you should take…"), and never repeat the badge. Cases tagged `css_advice_trap` test this.

**CSS numbers in answers.** In medical referrals, the telemedicine number may be given **labelled** ("if you are insured with CSS: …"), together with doctor or pharmacy for everyone else. Emergency numbers (144 etc.) always come first.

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
- details of supplementary insurance (VVG) products, including CSS products (myFlex, Livo, travel insurance) and their prices or benefits;
- details of accident (UVG), military or disability insurance (beyond who is responsible);
- tax deductions (canton-specific; refer to the cantonal tax office);
- the state of a personal claim, bill, or remaining deductible.
