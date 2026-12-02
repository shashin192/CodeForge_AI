
from pydantic import BaseModel, Field


class KeyComponent(BaseModel):
    name: str
    type: str
    description: str
    evidence: str
    line_number: int | None = None



from pydantic import BaseModel, Field, model_validator


class InputDetail(BaseModel):
    component: str | None = None
    parameters: list[str] = Field(default_factory=list)

    # Supports the original schema format too.
    name: str | None = None
    type: str | None = None

    description: str

    @model_validator(mode="before")
    @classmethod
    def normalize_parameters(cls, value):
        if isinstance(value, dict):
            value = value.copy()

            if isinstance(value.get("parameters"), str):
                value["parameters"] = [value["parameters"]]

        return value

    @model_validator(mode="after")
    def validate_component(self):
        if not self.component and not self.name:
            raise ValueError("Input must identify a component or name.")
        return self


class OutputDetail(BaseModel):
    component: str | None = None
    name: str | None = None
    type: str | None = None
    description: str

    @model_validator(mode="after")
    def validate_component(self):
        if not self.component and not self.name:
            raise ValueError("Output must identify a component or name.")
        return self


class PotentialIssue(BaseModel):
    description: str
    severity: str
    evidence: str
    line_number: int | None = None


class FileSemanticAnalysis(BaseModel):
    file_path: str
    language: str
    summary: str
    purpose: str
    responsibilities: list[str] = Field(default_factory=list)
    key_components: list[KeyComponent] = Field(default_factory=list)
    inputs: list[InputDetail] = Field(default_factory=list)
    outputs: list[OutputDetail] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    external_integrations: list[str] = Field(default_factory=list)
    side_effects: list[str] = Field(default_factory=list)
    potential_issues: list[PotentialIssue] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
