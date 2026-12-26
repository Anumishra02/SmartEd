from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator


class RegionType(str, Enum):
    TEXT = "text"
    INLINE_FORMULA = "inline_formula"
    DISPLAY_FORMULA = "display_formula"
    CHEMICAL_FORMULA = "chemical_formula"
    CHEMICAL_STRUCTURE = "chemical_structure"
    REACTION_SCHEME = "reaction_scheme"
    RAY_DIAGRAM = "ray_diagram"
    CIRCUIT_DIAGRAM = "circuit_diagram"
    PLOT = "plot"
    TABLE = "table"
    OTHER_FIGURE = "other_figure"


class BBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float

    @model_validator(mode="after")
    def valid_extent(self):
        if self.x1 <= self.x0 or self.y1 <= self.y0:
            raise ValueError("BBox must have positive extent")
        return self


class Prediction(BaseModel):
    model: str
    model_version: str | None = None
    value: str | dict[str, Any]
    score: float | None = Field(default=None, ge=0, le=1)
    status: Literal["unverified", "verified", "rejected"] = "unverified"


class Region(BaseModel):
    id: str
    page_id: str
    type: RegionType
    bbox_pdf: BBox  # Always PDF points, never rendered pixels
    image_path: str | None = None
    source_text: str | None = None
    predictions: list[Prediction] = Field(default_factory=list)
    canonical_value: str | dict[str, Any] | None = None
    needs_review: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class PageRecord(BaseModel):
    id: str
    document_id: str
    index_zero_based: int
    width_pt: float
    height_pt: float
    render_dpi: int
    rendered_image: str
    native_text: str
    vector_paths_path: str
    raw_text_path: str
    regions: list[Region] = Field(default_factory=list)


class DocumentRecord(BaseModel):
    id: str  # SHA256 of original PDF bytes
    source_filename: str
    pages: list[PageRecord]
    schema_version: str = "0.1.0"
