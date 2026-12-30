from typing import List, Literal, Optional
from pydantic import BaseModel, Field

Urgency = Literal["emergency", "urgent", "soon", "routine", "self_care"]

class PatientInput(BaseModel):
    age_group: Literal["under_18", "18_39", "40_64", "65_plus"]
    sex: Optional[Literal["female", "male", "intersex", "prefer_not_to_say"]] = None
    symptoms: List[str] = Field(min_length=1, max_length=30)
    duration: str = Field(max_length=100)
    severity: Literal["mild", "moderate", "severe"]
    conditions: List[str] = []
    medications: List[str] = []
    notes: str = Field(default="", max_length=2000)
    consent_to_save: bool = False
    accepted_disclaimers: bool = False

class Condition(BaseModel):
    name: str
    why_relevant: str
    supporting_symptoms: List[str] = []
    non_fitting_symptoms: List[str] = []

class Assessment(BaseModel):
    summary: str
    potential_conditions: List[Condition]
    missing_information: List[str]
    follow_up_questions: List[str]
    warning_signs: List[str]
    recommended_next_steps: List[str]
    urgency: Urgency
    reference_sources: List[str] = Field(default_factory=list, description="Names/URLs of WHO, NIH, MedlinePlus, NHS or CDC pages only; empty if unsure")
    limitations: str
