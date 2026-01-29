"""
Pydantic models for email extraction output validation.
"""
from typing import Optional
from pydantic import BaseModel, Field, validator


class ShipmentExtraction(BaseModel):
    """Schema for extracted shipment details from email."""
    
    id: str = Field(..., description="Email identifier")
    product_line: Optional[str] = Field(None, description="Product line: pl_sea_import_lcl or pl_sea_export_lcl")
    origin_port_code: Optional[str] = Field(None, description="5-letter UN/LOCODE for origin port")
    origin_port_name: Optional[str] = Field(None, description="Canonical port name from reference")
    destination_port_code: Optional[str] = Field(None, description="5-letter UN/LOCODE for destination port")
    destination_port_name: Optional[str] = Field(None, description="Canonical port name from reference")
    incoterm: Optional[str] = Field(None, description="Incoterm (FOB, CIF, CFR, EXW, DDP, DAP, FCA, CPT, CIP, DPU)")
    cargo_weight_kg: Optional[float] = Field(None, description="Cargo weight in kg, rounded to 2 decimals")
    cargo_cbm: Optional[float] = Field(None, description="Cargo volume in CBM, rounded to 2 decimals")
    is_dangerous: bool = Field(False, description="Whether cargo is dangerous goods")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "EMAIL_001",
                "product_line": "pl_sea_import_lcl",
                "origin_port_code": "HKHKG",
                "origin_port_name": "Hong Kong",
                "destination_port_code": "INMAA",
                "destination_port_name": "Chennai",
                "incoterm": "FOB",
                "cargo_weight_kg": 500.0,
                "cargo_cbm": 2.5,
                "is_dangerous": False
            }
        }
    
    @validator('incoterm')
    def validate_incoterm(cls, v):
        """Ensure incoterm is uppercase if provided."""
        if v is not None:
            return v.upper()
        return v
    
    @validator('cargo_weight_kg', 'cargo_cbm', pre=True)
    def round_floats(cls, v):
        """Round numeric fields to 2 decimal places."""
        if v is not None and isinstance(v, (int, float)):
            return round(float(v), 2)
        return v


class ExtractionResponse(BaseModel):
    """Response containing list of extracted shipments."""
    extractions: list[ShipmentExtraction]
    total_count: int
    failed_count: int = 0
