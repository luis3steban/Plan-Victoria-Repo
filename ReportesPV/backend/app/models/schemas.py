"""
Data models for MCP Chat Backend
"""
from typing import Optional, Any, Dict, List
from pydantic import BaseModel, Field, ConfigDict
from bson import ObjectId


class PyObjectId(ObjectId):
    """Custom ObjectId class for Pydantic"""
    
    @classmethod
    def __get_validators__(cls):
        yield cls.validate
    
    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid objectid")
        return ObjectId(v)
    
    @classmethod
    def __get_pydantic_json_schema__(cls, field_schema):
        field_schema.update(type="string")


class BaseMongoModel(BaseModel):
    """Base model for MongoDB documents"""
    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    
    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        json_encoders={ObjectId: str}
    )


class ChatRequest(BaseModel):
    """Chat request model"""
    message: str = Field(..., min_length=1, max_length=10000)
    show_raw: Optional[bool] = Field(default=False)
    use_llm: Optional[bool] = Field(default=False)


class PDFRequest(BaseModel):
    """PDF generation request model"""
    filename: Optional[str] = Field(default=None, max_length=255)


class MCPToolSpec(BaseModel):
    """MCP tool specification"""
    name: str
    description: str


class MCPPayload(BaseModel):
    """MCP request payload"""
    tool: str
    payload: Dict[str, Any]
    intent: Optional[str] = None


class MongoQuery(BaseModel):
    """MongoDB query model"""
    tool: str = "mongo"
    collection: str = "answers"
    filter: Dict[str, Any] = Field(default_factory=dict)
    projection: Optional[Dict[str, Any]] = None
    sort: Dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(default=5, ge=1, le=1000)


class SurveyData(BaseModel):
    """Survey data model"""
    answer_number: Optional[str] = None
    name_customer: Optional[str] = None
    category_customer: Optional[str] = None
    id_agent: Optional[str] = None
    municipality: Optional[str] = None
    totalScore: Optional[float] = None
    month: Optional[int] = None
    year: Optional[int] = None
    date: Optional[str] = None
    fields: List[Dict[str, Any]] = Field(default_factory=list)
    photos: List[str] = Field(default_factory=list)


class CustomerData(BaseModel):
    """Customer data model"""
    name: str
    category: Optional[str] = None
    municipality: Optional[str] = None
    name_agent: Optional[str] = None
    executive_gsk: Optional[str] = None
    region: Optional[str] = None
    total_surveys: Optional[int] = None
    avg_score: Optional[float] = None


class MemoryEntry(BaseModel):
    """Memory entry model"""
    text: str
    when: str


class MemoryData(BaseModel):
    """Memory data model"""
    notes: List[MemoryEntry] = Field(default_factory=list)
    prefs: Dict[str, Any] = Field(default_factory=dict)


class APIResponse(BaseModel):
    """Generic API response model"""
    success: bool = True
    data: Optional[Any] = None
    message: Optional[str] = None
    error: Optional[str] = None


class ChatResponse(APIResponse):
    """Chat response model"""
    conversational_agent: Optional[str] = None
    raw: Optional[Any] = None
    file_path: Optional[str] = None


class PDFResponse(APIResponse):
    """PDF generation response model"""
    file_path: Optional[str] = None
    filename: Optional[str] = None


class HealthResponse(BaseModel):
    """Health check response model"""
    status: str = "healthy"
    timestamp: str
    version: str
    dependencies: Dict[str, str] = Field(default_factory=dict)