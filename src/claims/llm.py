"""Build the Groq-backed model functions (the only module that uses LangChain models).

`build_extractor` reads claim fields (feature 001); `build_medical_reviewer` answers one
clinical consistency question per borderline line (feature 003).
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from claims.adjudication_models import MedicalReviewAnswer, MedicalReviewRequest
from claims.agents.adjudication_agent import MedicalReviewer
from claims.agents.intake_agent import Extractor
from claims.models import ClaimExtraction

SYSTEM_PROMPT = (
    "You extract fields from one synthetic health insurance claim document written in "
    "Markdown into the nested claim fields: claim details, patient with policy, provider with "
    "address, diagnoses and line items. Copy each value exactly as it is written in the "
    "document, including dates, amounts with currency symbols and codes. If a field is not "
    "present, leave it empty. Never guess, infer or invent values, and never calculate totals. "
    "Keep diagnoses and line items in document order. Put only the code in each code field "
    "and any description in the description field. For a line item's diagnosis pointers, "
    "list the diagnosis sequence numbers it refers to, only if the document states them. "
    "If the document is JSON, read values from nested objects too: for example, copy "
    "totals.total_billed into total_billed (copying a stated total is not calculating one)."
)


def build_extractor(model: str, api_key: str) -> Extractor:
    """Return a function that sends one claim document to the model and returns its fields."""
    chat = ChatGroq(model=model, api_key=api_key, temperature=0)
    # json_schema avoids tool-name mismatches seen with function calling on Groq gpt-oss.
    structured = chat.with_structured_output(ClaimExtraction, method="json_schema")

    def extract(markdown_text: str) -> ClaimExtraction:
        result = structured.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=markdown_text)]
        )
        if not isinstance(result, ClaimExtraction):
            raise ValueError("model did not return claim fields")
        return result

    return extract


MEDICAL_REVIEW_PROMPT = (
    "You review synthetic demo health insurance claims. You are given one procedure code with "
    "its description and the diagnosis codes the provider linked to it. Answer only whether "
    "the procedure is clinically consistent with those diagnoses. Do not decide payment, "
    "coverage or amounts. List short concerns when you have doubts, and give a confidence "
    "from 0.0 to 1.0. If you are not sure, say not consistent with low confidence."
)


def build_medical_reviewer(model: str, api_key: str) -> MedicalReviewer:
    """Return a function that asks the model about one procedure and its diagnoses.

    Only codes and descriptions are sent: never patient names, IDs, dates or policy numbers.
    """
    chat = ChatGroq(model=model, api_key=api_key, temperature=0)
    structured = chat.with_structured_output(MedicalReviewAnswer, method="json_schema")

    def review(request: MedicalReviewRequest) -> MedicalReviewAnswer:
        result = structured.invoke(
            [
                SystemMessage(content=MEDICAL_REVIEW_PROMPT),
                HumanMessage(content=request.model_dump_json()),
            ]
        )
        if not isinstance(result, MedicalReviewAnswer):
            raise ValueError("model did not return a medical review")
        return result

    return review
