# MongoDB initialization script
db = db.getSiblingDB('ssa');

// Create collections
db.createCollection('answers');
db.createCollection('customers');

// Create indexes for better performance
db.answers.createIndex({ "name_customer": 1 });
db.answers.createIndex({ "totalScore": -1 });
db.answers.createIndex({ "date": -1 });
db.answers.createIndex({ "month": 1, "year": 1 });
db.answers.createIndex({ "category_customer": 1 });
db.answers.createIndex({ "municipality": 1 });
db.answers.createIndex({ "id_agent": 1 });
db.answers.createIndex({ "fields.question": "text", "fields.answer": "text" });

db.customers.createIndex({ "name": 1 });
db.customers.createIndex({ "category": 1 });
db.customers.createIndex({ "municipality": 1 });
db.customers.createIndex({ "name_agent": 1 });

// Insert sample data (optional)
db.answers.insertMany([
  {
    "answer_number": "ANS001",
    "name_customer": "Cliente Ejemplo 1",
    "category_customer": "Clientes Master",
    "id_agent": "Agente 1",
    "municipality": "Bogotá",
    "totalScore": 85.5,
    "month": 12,
    "year": 2024,
    "date": "2024-12-01T10:00:00Z",
    "fields": [
      {
        "question": "¿Disponibilidad de productos?",
        "answer": ["SENSODYNE", "PARODONTAX", "LISTERINE"]
      },
      {
        "question": "¿Planometría correcta?",
        "answer": "correct"
      },
      {
        "question": "¿Número de cajones?",
        "answer": "5"
      }
    ],
    "photos": []
  },
  {
    "answer_number": "ANS002", 
    "name_customer": "Cliente Ejemplo 2",
    "category_customer": "Clientes Senior",
    "id_agent": "Agente 2",
    "municipality": "Medellín",
    "totalScore": 92.0,
    "month": 12,
    "year": 2024,
    "date": "2024-12-02T14:30:00Z",
    "fields": [
      {
        "question": "¿Disponibilidad de productos?",
        "answer": ["SENSODYNE", "COLGATE"]
      },
      {
        "question": "¿Planometría correcta?",
        "answer": "correct"
      },
      {
        "question": "¿Número de cajones?",
        "answer": "8"
      }
    ],
    "photos": []
  }
]);

db.customers.insertMany([
  {
    "name": "Cliente Ejemplo 1",
    "category": "Clientes Master",
    "municipality": "Bogotá",
    "name_agent": "Agente 1",
    "executive_gsk": "Agente 1",
    "region": "Andina",
    "total_surveys": 45,
    "avg_score": 85.5
  },
  {
    "name": "Cliente Ejemplo 2",
    "category": "Clientes Senior", 
    "municipality": "Medellín",
    "name_agent": "Agente 2",
    "executive_gsk": "Agente 2",
    "region": "Andina",
    "total_surveys": 32,
    "avg_score": 92.0
  }
]);

print('Database initialized successfully');