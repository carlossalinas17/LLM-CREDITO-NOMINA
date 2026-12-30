# Receipt Validation Specification

## Purpose

Deterministic code decides which extracted fields are accepted and which go to review. Required fields are defined in `receipt-extraction`. All identifiers below are synthetic, with an impossible birth date (February 30).

## Requirements

### Requirement: Amounts in integer cents

**Slice**: S2

Printed amounts MUST be converted exactly to integer cents. An amount that is ambiguous or has more than two decimals MUST go to review and MUST NOT be rounded.

#### Scenario: Printed amount

- GIVEN the printed amount `$10,000.00`
- WHEN it is converted
- THEN the value is 1,000,000 cents

#### Scenario: Ambiguous amount

- GIVEN the printed amount `10.000,00`
- WHEN it is converted
- THEN the field goes to review with no value in cents

### Requirement: RFC validation

**Slice**: S2

An RFC MUST match the SAT pattern. Impossible calendar dates that match the pattern MUST be accepted. A pattern or check digit failure MUST send the field to review; neither rejects the receipt.

#### Scenario: Impossible date

- GIVEN the RFC `ZUQX850230AB4`, whose check digit is correct
- WHEN it is validated
- THEN it passes

#### Scenario: Wrong check digit

- GIVEN the RFC `ZUQX850230AB5`
- WHEN it is validated
- THEN the field goes to review with a check digit reason

### Requirement: CURP format validation

**Slice**: S2

A CURP MUST match the SAT pattern, including impossible calendar dates. Validation is **format only**: no official check digit algorithm was found, so the system MUST NOT claim to verify it.

#### Scenario: Impossible date

- GIVEN the CURP `ZUQX850230HDFRRL07`
- WHEN it is validated
- THEN it passes

#### Scenario: Month outside the pattern

- GIVEN the CURP `ZUQX851330HDFRRL07`
- WHEN it is validated
- THEN the field goes to review

### Requirement: Evidence check

**Slice**: S3

A field MUST go to review unless its evidence fragment appears in the source text, ignoring whitespace differences, and contains the value as printed.

#### Scenario: Evidence found

- GIVEN source text containing `NETO A PAGAR 10,000.00`
- WHEN net pay `10,000.00` cites that fragment
- THEN the evidence check passes

#### Scenario: Evidence missing or not in the text

- GIVEN a field whose fragment is empty or absent from the source text
- WHEN evidence is checked
- THEN the field goes to review

### Requirement: Net pay arithmetic

**Slice**: S3

> **Verified 2026-12-22** against the SAT payroll filling guide (*Guía de llenado del comprobante del recibo de pago de nómina y su complemento*, CFDI 4.0 / nómina 1.2, revision 8, 16 Jan 2026): `SubTotal` = `TotalPercepciones` + `TotalOtrosPagos` (p. 19), `Descuento` = `TotalDeducciones` (p. 19), `Total` = `SubTotal` − `Descuento` (p. 9). AGENTS.md ("earnings minus deductions equals net pay") MUST be corrected in slice S1.

Net pay (CFDI `Total`) MUST equal total earnings (`TotalPercepciones`) + total other payments (`TotalOtrosPagos`) − total deductions (`TotalDeducciones`), in integer cents with no tolerance. All three totals are optional in `nomina12`: an absent total counts as zero, but total earnings or total other payments MUST be present, otherwise the amounts go to review. An absent total that `receipt-extraction` requires (total earnings or total deductions) counts as zero here and MUST still go to review as a missing required field. On failure, all the amounts involved MUST go to review.

#### Scenario: Totals agree

- GIVEN earnings 1,250,000, other payments 40,000, deductions 290,000 and net pay 1,000,000 cents
- WHEN the arithmetic is checked
- THEN it passes

#### Scenario: One cent off

- GIVEN the same totals with net pay 1,000,001 cents
- WHEN the arithmetic is checked
- THEN the four amounts go to review

### Requirement: Line sums match totals

**Slice**: S3

The extracted earning lines MUST add up to total earnings, the deduction lines to total deductions, and the other payment lines to total other payments, in integer cents with no tolerance. On a mismatch, that total and its lines MUST go to review. This catches a line the extraction omitted, which would otherwise understate existing loans and overstate the discount capacity.

#### Scenario: Deduction lines agree

- GIVEN deduction lines of 200,000 and 90,000 cents and total deductions of 290,000 cents
- WHEN the rule runs
- THEN no field goes to review

#### Scenario: Omitted loan line

- GIVEN total deductions of 290,000 cents and a single extracted deduction line of 90,000 cents
- WHEN the rule runs
- THEN total deductions and the deduction lines go to review
- AND the discount capacity is withheld

### Requirement: Coherent period

**Slice**: S3

Period start and end MUST be real calendar dates, with start on or before end. Otherwise both MUST go to review.

#### Scenario: Valid period

- GIVEN a period from 2026-11-01 to 2026-11-15
- WHEN it is checked
- THEN it passes

#### Scenario: Reversed period

- GIVEN a period from 2026-11-15 to 2026-11-01
- WHEN it is checked
- THEN both dates go to review

### Requirement: XML comparison

**Slice**: S5

When the XML is supplied, each extracted field MUST be compared with it. A mismatch MUST send the field to review and MUST NOT overwrite the extracted value. An unreadable XML MUST send the receipt to review. Without XML, the comparison is skipped.

#### Scenario: Net pay differs

- GIVEN extracted net pay 1,000,000 and XML net pay 960,000 cents
- WHEN the fields are compared
- THEN net pay goes to review and stays 1,000,000

#### Scenario: No XML

- GIVEN a receipt without XML
- WHEN it is validated
- THEN no field goes to review because of the missing XML

### Requirement: Review outcome

**Slice**: S3

A receipt MUST go to review when any field is in review or its payroll type is extraordinary. Every review MUST name the rule that caused it.

#### Scenario: Clean ordinary receipt

- GIVEN an ordinary receipt whose fields pass every rule
- WHEN the outcome is computed
- THEN it is accepted

#### Scenario: Extraordinary receipt

- GIVEN an extraordinary receipt whose fields pass every rule
- WHEN the outcome is computed
- THEN it goes to review with an extraordinary payroll reason
