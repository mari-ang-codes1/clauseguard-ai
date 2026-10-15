# Especificación de Arquitectura: ClauseGuard (Enterprise Contract Risk Platform)

## 1. Contexto y Objetivo
ClauseGuard es una plataforma Full-Stack distribuida para la auditoría automatizada de contratos corporativos (NDAs, SaaS, proveedores). Permite a usuarios autenticados subir PDFs o probar con contratos demo en 1 clic, procesarlos de forma asíncrona en segundo plano mediante colas (Redis + Celery), calcular un Score de Salud Contractual (0-100) con detección de cláusulas críticas mediante OpenAI Structured Outputs, y exportar reportes ejecutivos desde un dashboard moderno en React + TypeScript.

## 2. Stack Tecnológico (Multi-Servicio)
- **Backend API:** FastAPI (Python 3.11+), SQLAlchemy 2.0, Alembic, Pydantic v2
- **Base de Datos:** PostgreSQL 16 (con fallback configurable a SQLite para pruebas locales rápidas)
- **Colas y Workers:** Redis 7 + Celery (procesamiento asíncrono distribuido y reintentos automáticos)
- **IA & Extracción:** OpenAI SDK (Structured Outputs) + pypdf
- **Seguridad:** OAuth2 con JWT (PyJWT) + Passlib (bcrypt)
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS + Lucide Icons
- **Infraestructura & Calidad:** Docker Compose (5 servicios), Pytest, Vitest, Ruff

## 3. Requisitos Funcionales (RF)
- **RF-01 Autenticación y Multi-Tenancy:** Registro (`POST /api/auth/register`), login con JWT (`POST /api/auth/login`) y perfil (`GET /api/auth/me`). Cada usuario solo accede a sus propios contratos.
- **RF-02 Ingesta Asíncrona y Modo Demo:**
  - `POST /api/contracts/upload` guarda el PDF, crea el registro en estado `PENDING` y despacha la tarea a Celery en Redis, devolviendo `202 Accepted` con el `job_id`.
  - `POST /api/contracts/demo` genera y encola al instante un contrato realista de prueba (ej. SaaS MSA o NDA con cláusulas trampa) para demostrar el flujo completo con 1 clic sin necesitar un PDF externo.
- **RF-03 Motor de Auditoría IA y Score de Salud:** El worker de Celery extrae el texto y utiliza OpenAI Structured Outputs para generar: tipo de contrato, partes involucradas, fecha de vencimiento, valor económico, **Score de Salud Contractual (0 a 100)**, nivel de riesgo global (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), lista de cláusulas riesgosas (con cita textual, explicación del impacto y redacción alternativa sugerida). Actualiza estado a `COMPLETED` o `FAILED` con reintentos automáticos.
- **RF-04 Gestión, Búsqueda y Reporte Ejecutivo:** Endpoints `GET /api/contracts` (paginado y filtrable por estado o nivel de riesgo), `GET /api/contracts/{id}`, `GET /api/contracts/{id}/report` (exportación en Markdown/JSON limpio) y `DELETE /api/contracts/{id}`.
- **RF-05 Dashboard Ejecutivo:** Endpoint `GET /api/dashboard/metrics` con promedio de Score de Salud, distribución por nivel de riesgo, contratos próximos a vencer y tasa de procesamiento.
- **RF-06 Frontend SPA en React + TypeScript:** Interfaz moderna en `frontend/` con Login/Registro, Dashboard con KPIs y semáforos de riesgo, botón de "Probar Contrato Demo (1 clic)", zona de subida PDF con seguimiento en vivo (polling automático mientras haya tareas activas), vista detallada de cláusulas con sugerencias de redacción y descarga de reporte.

## 4. Requisitos No Funcionales (RNF)
- **RNF-01 Arquitectura Monorepo Limpia:** Separación estricta entre `backend/` (`api/`, `core/`, `models/`, `schemas/`, `services/`, `workers/`) y `frontend/` (`src/components/`, `src/pages/`, `src/services/`, `src/types/`).
- **RNF-02 Orquestación Completa:** `docker-compose.yml` funcional que levanta `db` (Postgres), `redis`, `backend`, `worker` y `frontend` con healthchecks y volúmenes persistentes.
- **RNF-03 Resiliencia y Manejo de Errores:** Manejo limpio de tokens expirados (401), PDFs corruptos o sin texto, y fallos de OpenAI sin tumbar el worker.
- **RNF-04 Seguridad:** Contraseñas hasheadas con bcrypt, JWT firmado desde variables de entorno y exclusión estricta de `.env` y archivos subidos en `.gitignore`.
- **RNF-05 Suite de Pruebas Integral:** Pruebas de integración en `backend/tests/` (Pytest con mocks de OpenAI y Celery) y pruebas unitarias en `frontend/` (Vitest).
- **RNF-06 Documentación Nivel Arquitectura:** README en inglés con diagramas Mermaid (arquitectura de contenedores y flujo asíncrono), guía de despliegue con Docker Compose y referencia de API.

## 5. Estructura de Directorios Esperada
clauseguard-ai/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── core/        # config, security (JWT/bcrypt), database
│   │   ├── models/      # User, Contract
│   │   ├── schemas/     # Pydantic request/response & AI audit schemas
│   │   ├── services/    # AuthService, ContractService, AIAnalyzer, DemoGenerator
│   │   ├── workers/     # celery_app.py y tasks.py
│   │   └── api/         # deps.py, routes/ (auth, contracts, dashboard)
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── types/
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
└── AGENTS.md
