# Reflection: Data Quality and PII Governance

**Dataset:** `customers_raw.csv`, 220 customer records. **Outcome:** 144 records (65.5%) cleaned, validated and masked; 76 (34.5%) quarantined for correction at the source.

## 1. Top 5 data quality issues

92 records (42%) had at least one problem, and every record from line 134 to the end of the file was affected: a sign of one faulty import or source system.

| # | Issue | Fix | Impact if left unfixed |
|---|---|---|---|
| 1 | **Duplicate customer IDs:** 4 IDs each used by two *different* people | Both records quarantined: no way to tell which ID is wrong | Two customers' accounts or payments merged into one |
| 2 | **Invalid dates of birth:** 4 impossible (e.g. 30 February), 4 aged over 150, 4 in the future, 4 in other layouts | The 4 in other layouts converted; the rest quarantined | Wrong ages; failed identity checks |
| 3 | **Impossible incomes:** 4 negative, 4 above $10M | Quarantined | Average income of $872,601 against a median of $126,501 |
| 4 | **Missing values:** 20 across name, email, phone, address and income | Quarantined; nothing invented | Customers who cannot be contacted |
| 5 | **Inconsistent formats:** phones in 7 layouts, account status written 11 ways (e.g. `ACTIVE-ish`), names in the wrong case | Standardised where only one correct value existed (32 values) | Filters silently missing records, e.g. "active" missing "ACTIVE" |

The rule throughout: **fix only what has exactly one correct answer**. A placeholder such as an income of 0 looks real and would quietly mislead later analysis.

## 2. Risk assessment

**PII** (personally identifiable information) is data that can identify a person. Seven of the ten columns contain it. **High sensitivity:** email, phone and address (identify and contact a person), and date of birth and income (used for identity theft and targeted fraud). **Medium:** first and last names, since names are often shared (16 appear more than once).

200 customers have all seven fields: everything needed to impersonate them. The less obvious risk is **quasi-identifiers**, details that name no one alone but do in combination: date of birth plus ZIP code singled out **every** customer. Overall risk of the raw file: **high**. Access should be limited to those who need raw values.

## 3. Masking trade-offs: utility vs privacy

Masking deliberately keeps some detail so the data stays useful: initials and birth year (age analysis), email domain and the last 4 phone digits (contact data quality), unmasked income (financial analysis) and customer ID (linking back to the source). The cost:

| Still visible after masking | Customers it singles out |
|---|---|
| Initials + birth year | 140 of 144 (97%) |
| Last 4 phone digits | 142 of 144 |
| Income | 144 of 144 |

So the masked file is **pseudonymised** (hard to read at a glance), **not anonymous**: someone who knows a little about a customer could still find their record, and the customer ID reverses the masking for anyone with the raw file. It must still be protected as personal data. Removing addresses did close the date-of-birth-plus-ZIP gap. Further options, each costing some usefulness: income bands, no initials, and new random IDs before data leaves the company. The before/after masking sample also contains real PII by design, and needs the same protection as the raw file.

## 4. Validation strategy

Every record is checked against the brief's rules (formats, lengths, allowed values, ranges), plus two added after exploring the data: ages between 0 and 150, and no creation dates in the future. The validator found 100 failures in 92 records, matching manual exploration exactly, and **zero** in the 144 cleaned records. Its limits:

- **Valid is not true.** A well-formed but wrong email passes: validation shows data is plausible, not correct.
- **"Letters only" is too strict for real names** such as O'Brien or Nguyễn.
- **Rules based on "today" change daily.** A creation date of 3 December failed on the 2nd and passed on the 3rd. A fixed reference date (the extract date) makes results repeatable.
- **Some failures are questions.** "closed" may be a real account status missing from the rules.

Since failing records are quarantined, stricter rules mean more customers held back: rule strictness is a business decision, not only a technical one.

## 5. Production operations

The pipeline runs in Apache Airflow, a workflow scheduler, **daily at midnight UTC**, with each step (load, clean, validate, detect PII, mask, report) as a separate task, so a failure shows exactly where it happened. A failed step is **retried twice**, 30 seconds apart, then an **email alert** is sent and later steps are skipped. The report step still runs, recording the failure and flagging outputs left over from earlier runs, so old data is not mistaken for new. Two **quality gates** stop bad data spreading: masking only starts if the cleaned data passes validation, and the masked file is deleted if any full email or phone number remains.

For real production: alert on *data* problems as well as crashes (e.g. over 10% quarantined, or no new data); store the email password in a secrets manager; set access controls and a retention period for raw and quarantined files; and run Airflow's components as separate, monitored services.

## 6. Lessons learned

1. **Explore before cleaning.** Most problems turned out to be unfixable, which changed the strategy from "repair everything" to "repair what is certain, quarantine the rest".
2. **Problems cluster, so fix the source.** One bad batch caused nearly every issue.
3. **Invalid data can still be personal data.** The malformed `spaced name@example.com` still contains a real-looking email.
4. **Masked is not anonymous.** Harmless-looking details combined identified almost everyone.
5. **Quarantine needs an owner.** Held-back records are real customers; without someone to correct them, they are silently lost.
