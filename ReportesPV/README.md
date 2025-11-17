# MCP Chat Backend - Production Ready

A structured, modular, and production-ready backend for the MCP Chat system, converted from monolithic files to a clean architecture with Docker support.

## 🏗️ Architecture

```
.
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application and endpoints
│   ├── models/              # Pydantic models and schemas
│   │   ├── __init__.py
│   │   └── schemas.py
│   ├── core/                # Business logic and processing
│   │   ├── __init__.py
│   │   ├── heuristics.py    # Local heuristics engine
│   │   ├── processor.py     # Query processing engine
│   │   └── formatter.py     # Response formatting
│   ├── services/            # External service integrations
│   │   ├── __init__.py
│   │   ├── mcp_service.py   # MCP tool calls
│   │   ├── mongo_service.py # MongoDB operations
│   │   ├── llm_service.py   # LLM integration
│   │   ├── pdf_service.py   # PDF generation
│   │   └── notification_service.py # Email/Drive notifications
│   └── utils/               # Utilities and helpers
│       ├── __init__.py
│       ├── helpers.py       # General utilities
│       └── memory.py        # Memory management
├── config/
│   ├── __init__.py
│   └── settings.py          # Configuration management
├── scripts/                 # Deployment and utility scripts
│   └── init-mongo.js       # MongoDB initialization
├── requirements.txt         # Python dependencies
├── Dockerfile              # Docker configuration
├── docker-compose.yml      # Docker Compose setup
└── README.md               # This file
```

## 🚀 Features

### Core Functionality (Preserved from Original)
- **Exact Same Logic**: All business logic from the original monolithic files is preserved
- **Query Processing**: Same heuristics and LLM fallback mechanisms
- **Response Formatting**: Identical conversational formatting
- **PDF Generation**: Same PDF generation with email/Drive integration
- **Memory Management**: Local memory system for preferences

### Production Enhancements
- **Modular Architecture**: Clean separation of concerns
- **Configuration Management**: Environment-based configuration with Pydantic
- **Error Handling**: Comprehensive error handling and logging
- **Type Safety**: Full TypeScript-like type annotations with Pydantic
- **API Documentation**: Auto-generated OpenAPI/Swagger documentation
- **Health Checks**: Built-in health check endpoints
- **Docker Support**: Full containerization with Docker Compose

## 🛠️ Quick Start

### Using Docker Compose (Recommended)

1. **Clone and Setup**
```bash
git clone <your-repo>
cd <your-repo>
cp app/.env.example .env
# Edit .env with your configuration
```

2. **Start Services**
```bash
docker-compose up -d
```

3. **Access API**
- API Documentation: http://localhost:8000/docs
- Health Check: http://localhost:8000/health

### Local Development

1. **Install Dependencies**
```bash
pip install -r requirements.txt
```

2. **Run the Application**
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 📡 API Endpoints

### POST /chat
Main chat endpoint with exact same behavior as CLI
```json
{
  "message": "mejores clientes de diciembre",
  "show_raw": false,
  "use_llm": false
}
```

### POST /generate_pdf
Generate PDF from last query result
```json
{
  "filename": "custom_report.pdf"
}
```

### GET /health
Health check with dependency status
```json
{
  "status": "healthy",
  "timestamp": "2024-12-01 10:00:00 UTC",
  "version": "2.0.0",
  "dependencies": {
    "mcp": "http://localhost:8080/tools",
    "mongo": "mongodb://localhost:27017",
    "llm": "available",
    "pdf": "available",
    "email": "configured",
    "drive": "configured"
  }
}
```

## ⚙️ Configuration

### Environment Variables

Create a `.env` file from `app/.env.example`:

```bash
# Database
MONGO_URI=mongodb://admin:password@localhost:27017/ssa?authSource=admin
DB_NAME=ssa

# MCP
MCP_MONGODB_URL=http://localhost:8080/tools

# OpenAI (optional)
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-4o-mini

# Email (optional)
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password
RECIPIENT_EMAIL=recipient@example.com

# Google Drive (optional)
SERVICE_ACCOUNT_FILE=secrets/service-account.json
DRIVE_FOLDER_ID=your_folder_id
```

## 🐳 Docker Services

- **mongodb**: MongoDB with initialization scripts and indexes
- **backend-api**: FastAPI application with health checks
- **mcp-server**: Your MCP service (replace with actual image)
- **nginx**: Reverse proxy (optional for production)

## 🔧 Development

### Code Structure

- **Models** (`app/models/`): Pydantic schemas for request/response validation
- **Core** (`app/core/`): Business logic, query processing, and response formatting
- **Services** (`app/services/`): External integrations (MCP, MongoDB, LLM, PDF, etc.)
- **Utils** (`app/utils/`): Shared utilities and helpers
- **Config** (`config/`): Configuration management

### Testing

```bash
# Run tests (when implemented)
pytest

# Type checking
mypy app/

# Linting
flake8 app/

# Formatting
black app/
```

## 📝 Migration from Monolithic

The original files have been refactored as follows:

| Original File | New Location | Functionality |
|---------------|--------------|---------------|
| `mcp_api.py` | `app/main.py` + API endpoints | FastAPI application |
| `mcp_chat.py` | `app/core/` + `app/services/` | Business logic |
| `pdf_report.py` | `app/services/pdf_service.py` | PDF generation |
| `pdf_send_drive.py` | `app/services/notification_service.py` | Email/Drive |
| `.env` | `app/.env.example` | Configuration |

All logic, functionality, and tools remain **exactly the same** - only the structure has changed.

## 🚀 Production Deployment

### Environment Setup
1. Set all required environment variables
2. Configure SSL certificates (if using nginx)
3. Set up monitoring and logging
4. Configure backup strategies

### Scaling
- Horizontal scaling with load balancer
- MongoDB replica sets
- Redis for caching (if needed)

---

**Note**: This backend maintains 100% functional compatibility with the original monolithic codebase while providing a production-ready, scalable architecture.