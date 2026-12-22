# Discount Capacity Specification

## Purpose

Code computes how much more can be discounted from one pay period, or states why it was not calculated. The cap is invented and illustrative.

## Requirements

### Requirement: Existing loan classification

**Slice**: S4

Existing loans MUST be the sum, in cents, of the deduction lines classified as follows:

| SAT deduction code | Existing loan |
|---|---|
| 009, 010, 011 | Always |
| 004 | Only when the concept matches the keyword list |
| Any other | Never |

The keyword list MUST be fixed and versioned in code. Matching MUST ignore case and accents. The LLM MUST NOT classify loans.

#### Scenario: Loan codes

- GIVEN deduction lines 010 for 150,000 cents, 011 for 50,000 cents and 002 for 90,000 cents
- WHEN existing loans are computed
- THEN the total is 200,000 cents

#### Scenario: Code 004 matches the list

- GIVEN a 004 line for 30,000 cents whose concept contains a listed keyword in different case
- WHEN existing loans are computed
- THEN the total is 30,000 cents

#### Scenario: Code 004 does not match

- GIVEN a 004 line for 30,000 cents whose concept contains no listed keyword
- WHEN existing loans are computed
- THEN the total is 0 cents

### Requirement: Capacity formula

**Slice**: S4

Capacity MUST be `max(0, round(cap × (net pay + existing loans)) − existing loans)`, in integer cents, with a cap of 4000 basis points. The result MUST be rounded once, half away from zero. It applies to the receipt's pay period and MUST NOT be converted to a monthly amount.

#### Scenario: Reference example

- GIVEN net pay 1,000,000 cents (10,000.00) and existing loans 200,000 cents (2,000.00)
- WHEN capacity is computed at 4000 basis points
- THEN it is 280,000 cents (2,800.00)

#### Scenario: Zero floor

- GIVEN net pay 500,000 cents and existing loans 400,000 cents
- WHEN capacity is computed at 4000 basis points
- THEN it is 0 cents, not −40,000

#### Scenario: Rounded once

- GIVEN net pay 3,001 cents and existing loans 1,001 cents
- WHEN capacity is computed at 4000 basis points
- THEN it is 600 cents, not the 599 obtained by rounding each part separately

#### Scenario: Exact half

- GIVEN net pay 1,002 cents, no existing loans and a test cap of 2500 basis points
- WHEN capacity is computed
- THEN 250.5 rounds to 251 cents

A test cap is needed here because 4000 basis points of a whole number of cents never ends in exactly one half.

### Requirement: Withheld capacity

**Slice**: S4

Capacity MUST be withheld when any required field is in review or the payroll type is extraordinary. A withheld result MUST carry its reasons and no amount, so it cannot be confused with a capacity of zero. An optional field or line that is printed and in review, for example because its value could not be parsed, MUST also withhold the capacity; only an absent optional field is neutral.

#### Scenario: Required field in review

- GIVEN an ordinary receipt whose RFC is in review
- WHEN capacity is requested
- THEN the result is withheld, names the RFC as the reason and has no amount

#### Scenario: Extraordinary receipt

- GIVEN an extraordinary receipt with every field accepted
- WHEN capacity is requested
- THEN the result is withheld with an extraordinary payroll reason

#### Scenario: Zero is not withheld

- GIVEN an accepted ordinary receipt with net pay 500,000 cents and existing loans 400,000 cents
- WHEN capacity is requested
- THEN the result is calculated and equals 0 cents
