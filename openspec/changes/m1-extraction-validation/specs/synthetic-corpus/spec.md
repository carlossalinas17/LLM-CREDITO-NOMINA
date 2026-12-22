# Synthetic Corpus Specification

## Purpose

A reproducible set of invented payroll receipts with known values, used to measure extraction without any real person's data.

**Cut line**: S5 and S6 deliver the corpus in one digital layout. Requirements marked S9 are dropped first.

## Requirements

### Requirement: Identities that belong to nobody

**Slice**: S5

Every RFC and CURP, including employer RFCs, MUST match the SAT pattern and contain an impossible calendar date. Surnames and employers MUST be invented. The README MUST explain this choice.

#### Scenario: Generated employee

- GIVEN any generated employee
- WHEN the RFC and CURP are inspected
- THEN both match the SAT pattern and share the same impossible birth date, such as February 30

#### Scenario: Generated RFC check digit

- GIVEN any receipt that is not tampered
- WHEN its employee RFC is validated
- THEN the check digit passes

### Requirement: XML ground truth

**Slice**: S5

Each receipt MUST have a CFDI XML with the `nomina12` complement that holds the expected value of every schema field: name, RFC, employer and net total in the CFDI, and the remaining fields in the complement.

#### Scenario: Values survive a round trip

- GIVEN a generated receipt with net pay 1,000,000 cents
- WHEN its XML is written and read back
- THEN every field equals the generated value, including net pay

### Requirement: Corpus size and coverage

**Slice**: S6

The corpus MUST hold 30 to 50 receipts and MUST include at least one of each case:

- other payments present, and absent;
- loan codes 009, 010 and 011;
- code 004 with and without a loan keyword;
- extraordinary payroll.

#### Scenario: Complete corpus

- GIVEN the generated corpus
- WHEN its receipts are counted by case
- THEN the total is between 30 and 50 and every listed case appears

### Requirement: Reproducible generation

**Slice**: S6

The same seed MUST produce the same values, XML and document text.

#### Scenario: Same seed twice

- GIVEN two runs with the same seed
- WHEN their outputs are compared
- THEN the values, XML and extracted document text are identical

### Requirement: Digital PDF layout

**Slice**: S6

Each receipt MUST be rendered as a PDF with a text layer that prints every schema field, including the payroll type and the SAT code, concept and amount of each deduction line. Printed values MUST match the XML unless the receipt is tampered.

#### Scenario: Printed values match

- GIVEN an untampered receipt
- WHEN the text of its PDF is read
- THEN every field present in its XML appears in that text

### Requirement: Tampered receipts

**Slice**: S6

The corpus MUST include a few tampered receipts, each labelled with the fields expected in review and the rule expected to catch them. They MUST cover at least the net pay arithmetic, the RFC check digit and a mismatch against the XML.

#### Scenario: Altered net pay

- GIVEN a receipt whose printed net pay was raised by 100,000 cents
- WHEN its label is read
- THEN it expects the amounts in review because of the net pay arithmetic

### Requirement: Additional layouts

**Slice**: S9 (after the cut line)

The corpus MUST use at least three visually different layouts and record the layout of each receipt.

#### Scenario: Layout variety

- GIVEN the S9 corpus
- WHEN receipts are grouped by layout
- THEN at least three layouts appear

### Requirement: Skewed scans

**Slice**: S9 (after the cut line)

Some receipts MUST be rendered as rotated page images with no text layer, and labelled as scans.

#### Scenario: Scan has no text layer

- GIVEN a receipt rendered as a scan rotated by 2 degrees
- WHEN it is read as a digital PDF
- THEN no text is found
