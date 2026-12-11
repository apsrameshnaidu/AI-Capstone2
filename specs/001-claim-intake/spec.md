# Feature Specification: Claim Intake Agents

**Feature Branch**: `001-claim-intake`

**Created**: 2026-12-10

**Status**: Implemented (revised 2026-12-10)

**Input**: User description: "Create two agents out of this: first agent will read the md files from a folder 'documents/claims_intake' and will convert that md file into json format and pass on to second agent and second agent will print that response in the console. Don't divide the md file into multiple md files." (revision of the original "claim intake agent" request)

## Overview

Claim intake is the first step of the claims pipeline. It is split into two agents:

- **Intake Agent** reads every claim document (Markdown `.md` file) in an input folder, converts each one into a structured JSON claim record and hands the results to the next agent.
- **Output Agent** receives the Intake Agent's response and prints it to the console so the user can see each claim as JSON.

The Output Agent is a stand-in for the later Claim Adjudication step: the hand-off between the two agents is the same hand-off adjudication will use later.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Convert claim documents to JSON (Priority: P1)

A claims processor puts one or more claim documents written in Markdown into a folder and runs claim intake on that folder. The Intake Agent reads each file and turns it into a JSON claim record with the standard claim fields.

**Why this priority**: Turning free-form claim documents into structured records is the core value of intake. Nothing downstream (adjudication, payment) can work without it.

**Independent Test**: Run the Intake Agent alone on a folder with sample claim files and check that it returns one JSON record per file with the expected field values.

**Acceptance Scenarios**:

1. **Given** a folder with one complete claim `.md` file, **When** the Intake Agent runs on the folder, **Then** it returns one JSON claim record whose fields match the values in the file.
2. **Given** a folder with three claim `.md` files, **When** the Intake Agent runs, **Then** it returns three JSON claim records, one per file, each tagged with its source file name.
3. **Given** a claim file that is missing a required field (for example the member ID), **When** the Intake Agent runs, **Then** the record is still returned, is marked as invalid and lists which required fields are missing.

---

### User Story 2 - Hand off and print the results (Priority: P2)

After intake finishes, the Intake Agent passes its response to the Output Agent, which prints every claim record as readable JSON along with a short summary (files read, valid claims, invalid claims).

**Why this priority**: It lets the user see the outcome and proves the agent-to-agent hand-off works, but it depends on Story 1 producing records.

**Independent Test**: Give the Output Agent a prepared intake response (without running the Intake Agent) and check the printed output contains each record and the correct summary counts.

**Acceptance Scenarios**:

1. **Given** an intake response with two valid claims, **When** the Output Agent receives it, **Then** it prints both claims as formatted JSON and a summary of "2 files, 2 valid, 0 invalid".
2. **Given** an intake response with one valid and one invalid claim, **When** the Output Agent receives it, **Then** it prints both, and the invalid claim shows its list of problems.
3. **Given** the user runs claim intake from the command line on a folder, **When** the run completes, **Then** the Intake Agent's response is passed to the Output Agent and printed without any manual step in between.

---

### Edge Cases

- **Empty folder**: no `.md` files found. The run finishes without error and the Output Agent prints a summary of "0 files".
- **Folder does not exist or cannot be read**: the run stops with a clear error message naming the folder.
- **Non-Markdown files in the folder** (for example `.txt`, `.pdf`): ignored, not counted.
- **Empty or unreadable `.md` file**: returned as an invalid record with a reason, and other files are still processed.
- **Invalid values** (for example a billed amount that is not a number, or a date that is not a real date): the record is marked invalid with the field and reason.
- **Conversion service unavailable** (if the Intake Agent uses an AI model to extract fields): that file is marked invalid with the reason, and the rest of the folder is still processed.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The Intake Agent MUST read every file with the `.md` extension (not subfolders) from the input folder. The input folder is `documents/claims_intake` (relative to the project root) by default, and the user MAY pass a different folder path on the command line.
- **FR-002**: The Intake Agent MUST convert each `.md` file, read as a whole, into one JSON claim record containing the claim fields listed under Key Entities. A claim file MUST NOT be divided into multiple `.md` files or into multiple records, and the system MUST NOT create, split or modify any `.md` file in the input folder.
- **FR-003**: Each claim record MUST include the name of the source file it came from.
- **FR-004**: The Intake Agent MUST check each record for required fields and valid values, and MUST mark each record as valid or invalid with a list of problems.
- **FR-005**: A problem with one file MUST NOT stop the other files from being processed.
- **FR-006**: The Intake Agent MUST return a single intake response containing all claim records and summary counts (files read, valid, invalid).
- **FR-007**: The Intake Agent MUST pass its response directly to the Output Agent.
- **FR-008**: The Output Agent MUST print each claim record to the console (standard output) as indented, human-readable JSON, followed by the summary counts.
- **FR-009**: The two agents MUST be runnable together from a single command that takes the folder path, and each agent MUST also be usable and testable on its own.
- **FR-010**: The system MUST NOT write member details from claim files to log files; printing claim records to the screen is the intended output.
- **FR-011**: Each agent MUST have basic automated tests covering its main success path and at least one failure case, with no live AI model calls in tests.

### Key Entities

- **Claim Document**: a Markdown file describing one health insurance claim in plain text, sections or a table.
- **Claim Record**: the JSON form of one claim. Fields: claim ID, member ID, member name, member date of birth, provider name, provider ID (NPI), date of service, diagnosis codes (list), procedure codes (list), billed amount, plus source file name, status (valid or invalid) and list of problems. Required fields: claim ID, member ID, provider ID, date of service, at least one procedure code and billed amount.
- **Intake Response**: what the Intake Agent hands to the Output Agent. Contains the list of claim records and summary counts (files read, valid, invalid).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For a set of 10 well-formed sample claim files, 100% are converted with every required field matching the source file.
- **SC-002**: Every claim file with a missing or invalid required field is flagged as invalid and the problem names the specific field.
- **SC-003**: A user can run intake on a folder and see the printed results with one command, with no manual steps between the two agents.
- **SC-004**: A folder of 10 claim files is processed and printed in under 1 minute.
- **SC-005**: All automated tests for both agents pass without network access.

## Assumptions

- Each `.md` file holds exactly one claim and is processed as one unit; files are never split.
- Claim files are placed in `documents/claims_intake` unless the user names another folder.
- Claim files may be in any reasonable Markdown layout (labeled lines, headings or a table); the Intake Agent is responsible for finding the fields regardless of layout.
- All claim files used in development and testing are synthetic. No real member data or PHI is used.
- The program runs from the command line; there is no web interface (per the constitution).
- Printing to the console is the only output for this feature. Saving JSON to files and passing records to Claim Adjudication are later features.
- Dates are normalized to `YYYY-MM-DD` and amounts to a number in US dollars.
