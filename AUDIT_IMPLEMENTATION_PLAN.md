# HexStrike AI Security Audit & Hardening Implementation Plan

## BLOCKER ASSESSMENT ✅

### Infrastructure Requirements
- **Docker**: ✅ Available (v28.0.4)
- **Docker Compose**: ✅ Available (v2.34.0)
- **Postgres + Redis**: ✅ Can be provisioned via Docker containers
- **Staging Environment**: ✅ Can provision using Docker Compose with separate staging profile

### Security Constraints
- **Offensive Tools Gating**: ✅ Implementable via RBAC + consent UI
- **Authorization Upload**: ✅ Will implement proof-of-authorization storage

**NO BLOCKERS IDENTIFIED** - All requirements can be implemented.

---

## IMPLEMENTATION ROADMAP

### Phase 1: Core Infrastructure (Tasks 1-3)
**Timeline**: 2-3 days

#### Task 1: Dependencies Hardening
- Pin all versions in requirements.txt with security patches
- Split requirements-api.txt and requirements-worker.txt
- Remove selenium/mitmproxy from API image
- Add security-focused dependencies (Flask-Limiter, SQLAlchemy, etc.)

#### Task 2: App Factory & Security Headers
- Refactor chat_box_server.py to Flask application factory pattern
- Implement Flask-CORS with strict origin controls
- Add Flask-Limiter (60 requests/minute per IP)
- Configure JWT with 30-minute expiry and secure secrets
- Add OWASP security headers:
  - Content-Security-Policy
  - X-Content-Type-Options: nosniff
  - X-Frame-Options: DENY
  - Referrer-Policy: strict-origin-when-cross-origin
- Set MAX_CONTENT_LENGTH=10MB
- Implement structured JSON logging with correlation IDs

#### Task 3: RBAC & Validation Framework
- Create comprehensive security_middleware.py
- Implement @require_roles() decorator with granular permissions
- Add @idempotent() decorator for duplicate request handling
- Create Pydantic schemas for all MCP payload validation
- Implement tool allowlist enforcement at request time

### Phase 2: Authentication & Persistence (Tasks 4-5)
**Timeline**: 2-3 days

#### Task 4: Frontend Security Enhancement
- Replace localStorage with sessionStorage for JWT tokens
- Implement proper Authorization: Bearer headers on all /api calls
- Add secure logout flow with token invalidation
- Implement CSRF protection

#### Task 5: Database Architecture
- Design SQLAlchemy models:
  - Users (with roles and permissions)
  - Jobs (security tool execution tracking)
  - Reports (scan results and artifacts)
  - AuditLogs (comprehensive security logging)
  - ChatSessions (persistent chat history)
- Create Alembic migration system
- Implement database seeding with admin user
- Migrate session storage to PostgreSQL

### Phase 3: Worker Queue & Sandboxing (Tasks 6-7)
**Timeline**: 3-4 days

#### Task 6: Redis Queue & Sandboxing
- Implement Redis + RQ worker architecture
- Create worker.py with:
  - Jailed subprocess execution
  - 120-second timeout enforcement
  - Resource limits (CPU, memory, disk)
  - Binary allowlist validation
  - Artifact storage (local disk in dev, S3-compatible in prod)
- Implement job status tracking and result retrieval

#### Task 7: MCP Configuration Hardening
- Update chat-box-ai-mcp.json with:
  - timeoutMs: 12000
  - Retry logic (max=3, exponential backoff 250ms + jitter)
  - toolsAllowlist enforcement
  - maxOutputTokens: 2048
- Implement MCP protocol security validation

### Phase 4: Containerization & Deployment (Tasks 8-9)
**Timeline**: 2-3 days

#### Task 8: Docker & Nginx Setup
- Create Dockerfile.api (Gunicorn with 4 workers, 2 threads)
- Create Dockerfile.worker (isolated security tools environment)
- Implement docker-compose.yml with:
  - API service
  - Worker service
  - Redis service
  - PostgreSQL service
  - Nginx reverse proxy
- Configure Nginx with:
  - TLS termination
  - Security headers
  - 10MB body size limit
  - Rate limiting

#### Task 9: CI/CD Pipeline
- Create GitHub Actions workflows:
  - Linting (ruff, black, isort)
  - Testing (pytest with coverage reporting)
  - Security scanning (bandit, semgrep, trivy)
  - Docker image building and registry push
  - Staging deployment on tag creation

### Phase 5: Testing & Observability (Tasks 10-11)
**Timeline**: 2-3 days

#### Task 10: Comprehensive Testing
- Implement pytest test suite:
  - Unit tests for all components
  - Integration tests for API endpoints
  - MCP contract tests
  - Idempotency tests with duplicate correlation IDs
- Create Locust load testing scripts
- Implement security testing (bandit, semgrep)
- Set up coverage reporting (target: >90%)

#### Task 11: Observability Stack
- Implement OpenTelemetry for Flask applications
- Configure structured logging with correlation IDs
- Set up error tracking and alerting
- Create monitoring dashboards:
  - API latency (P50, P95)
  - Queue depth monitoring
  - Job success/failure rates
  - Security event tracking

### Phase 6: Documentation & Policies (Task 12)
**Timeline**: 1-2 days

#### Task 12: Operational Documentation
- Create deployment runbooks
- Write rollback procedures
- Develop incident response playbooks
- Draft risk assessment policy for dual-use tools
- Implement consent UI for offensive security tools
- Create proof-of-authorization storage system

---

## ACCEPTANCE CRITERIA TARGETS

### Performance Metrics
- **API P95 Latency**: < 800ms
- **Error Rate**: < 0.5% per hour
- **Queue Stability**: Handle 3× load without degradation
- **Database Recovery**: < 30 minutes

### Security Requirements
- All OWASP security headers implemented
- Tool access restricted by allowlist
- Role-based access control enforced
- Audit logging for all security operations
- Consent mechanism for offensive tools

### Infrastructure Requirements
- Multi-environment support (dev/staging/prod)
- Automated deployment pipeline
- Comprehensive monitoring and alerting
- Disaster recovery procedures

---

## DELIVERABLES CHECKLIST

- [ ] Pull Request(s) with complete implementation
- [ ] Test reports (pytest + coverage)
- [ ] Load testing results (Locust)
- [ ] Security scan outputs (bandit, semgrep, trivy)
- [ ] Docker image tags and compose configuration
- [ ] Staging environment URL and admin credentials
- [ ] Operational runbooks and security policies
- [ ] Performance benchmarks and monitoring dashboards

---

**ESTIMATED TOTAL TIMELINE**: 12-18 days
**RISK LEVEL**: Medium (complex security requirements)
**TEAM SIZE RECOMMENDATION**: 2-3 developers + 1 security specialist