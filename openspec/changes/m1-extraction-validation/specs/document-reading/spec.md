# Document Reading Specification

## Purpose

Turn a receipt document into source text on the local machine. This text is what the LLM reads and what evidence is checked against. Amazon Textract is not part of this change.

**Cut line**: S6 reads digital PDFs. OCR is S9 and is dropped first.

## Requirements

### Requirement: Digital PDF text

**Slice**: S6

The system MUST read the text layer of a PDF locally, with pages in order, without calling any cloud service. It MUST NOT correct or complete the text.

#### Scenario: Digital receipt

- GIVEN a digital PDF that prints `NETO A PAGAR 10,000.00`
- WHEN it is read
- THEN the source text contains that fragment

#### Scenario: Several pages

- GIVEN a PDF with two pages of text
- WHEN it is read
- THEN the text of page 1 comes before the text of page 2

### Requirement: Documents that cannot be read

**Slice**: S6

A document that yields no text MUST be reported as having no readable text, never as a successful empty reading. A file that is not a valid PDF MUST be reported as unreadable. In both cases the receipt MUST go to review and the LLM MUST NOT be called.

#### Scenario: No text layer

- GIVEN a PDF with no text layer and no OCR available
- WHEN the receipt is processed
- THEN it goes to review with a no readable text reason
- AND the LLM is not called

#### Scenario: Damaged file

- GIVEN a file that is not a valid PDF
- WHEN the receipt is processed
- THEN it goes to review with an unreadable document reason
- AND the LLM is not called

### Requirement: Local OCR for scans

**Slice**: S9 (after the cut line)

When a document has no text layer, the system MUST obtain its text with OCR that runs locally. The rest of the pipeline MUST treat that text like any other source text, including the evidence check.

#### Scenario: Skewed scan

- GIVEN a scan rotated by 2 degrees that prints `NETO A PAGAR 10,000.00`
- WHEN it is read
- THEN the source text contains `10,000.00`

#### Scenario: Digital PDF does not use OCR

- GIVEN a PDF with a text layer
- WHEN it is read
- THEN the text layer is used and OCR does not run

#### Scenario: Blank scan

- GIVEN a scan of a blank page
- WHEN it is read
- THEN it is reported as having no readable text
