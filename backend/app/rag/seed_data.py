"""Sample multi-source business context.

Stands in for live connectors (Jira REST, CRM APIs, git hosting APIs). Each
category mirrors the shape of data a real ingestion pipeline would produce, so
replacing this module with actual connectors requires no agent changes.
"""

from .store import BusinessContextStore, Document

SEED_DOCUMENTS = [
    # ------------------------------------------------------------- Jira ---
    Document(
        id="jira-1",
        category="jira",
        title="PROJ-142: Checkout latency regression after v2.3 deploy",
        content=(
            "P1 bug. p95 checkout latency rose from 320ms to 1.4s after the v2.3 "
            "deploy of payments-service. Suspected N+1 query in the new tax "
            "calculation path. Assigned to Dana K. Sprint 18. Status: In Progress."
        ),
        source="jira:PROJ-142",
        metadata={"priority": "P1", "sprint": 18, "assignee": "Dana K."},
    ),
    Document(
        id="jira-2",
        category="jira",
        title="PROJ-151: Add SSO (Okta) support for enterprise tier",
        content=(
            "Epic for enterprise SSO. Requested by three enterprise prospects "
            "including Acme Corp. Scoped at 2 sprints: SAML assertion handling, "
            "SCIM provisioning, admin console toggles. Status: Backlog, target Q3."
        ),
        source="jira:PROJ-151",
        metadata={"type": "epic", "quarter": "Q3"},
    ),
    Document(
        id="jira-3",
        category="jira",
        title="PROJ-160: Flaky integration tests in orders pipeline",
        content=(
            "orders-service CI fails ~15% of runs on test_concurrent_checkout. Root "
            "cause: shared Postgres fixture without transaction isolation. Fix "
            "planned: per-test schemas. Status: To Do, Sprint 19."
        ),
        source="jira:PROJ-160",
        metadata={"sprint": 19},
    ),
    # -------------------------------------------------------------- CRM ---
    Document(
        id="crm-1",
        category="crm",
        title="Acme Corp — enterprise renewal at risk",
        content=(
            "Account: Acme Corp, ARR $240k, renewal 2026-09-30. Health: yellow. "
            "Blockers: missing SSO (see PROJ-151) and checkout latency complaints "
            "(PROJ-142). Champion: J. Rivera (VP Eng). Next step: exec sync on "
            "roadmap commitments."
        ),
        source="crm:acme-corp",
        metadata={"arr": 240000, "renewal": "2026-09-30", "health": "yellow"},
    ),
    Document(
        id="crm-2",
        category="crm",
        title="Globex — expansion opportunity, +$90k pipeline",
        content=(
            "Account: Globex, ARR $120k. Opportunity: add analytics module to 3 new "
            "business units, +$90k. Stage: negotiation, close date 2026-08-15. "
            "Decision maker asked for a security review and SOC2 report."
        ),
        source="crm:globex",
        metadata={"arr": 120000, "pipeline": 90000, "stage": "negotiation"},
    ),
    Document(
        id="crm-3",
        category="crm",
        title="Initech — churned Q2, post-mortem notes",
        content=(
            "Initech churned in Q2 ($60k ARR). Primary reasons: onboarding took 7 "
            "weeks and missing Jira integration for support workflows. Lesson: "
            "productize the Jira connector and cut onboarding to under 2 weeks."
        ),
        source="crm:initech",
        metadata={"churned": True, "arr": 60000},
    ),
    # ----------------------------------------------------- Repositories ---
    Document(
        id="repo-1",
        category="repositories",
        title="payments-service — README / architecture",
        content=(
            "Python FastAPI service handling checkout and tax calculation. Depends "
            "on Postgres and the rates-cache Redis cluster. v2.3 introduced the "
            "TaxEngine module; known issue: per-line-item rate lookups can trigger "
            "N+1 queries (fix: batch lookup in TaxEngine.calculate)."
        ),
        source="repo:payments-service",
        metadata={"language": "python", "framework": "fastapi"},
    ),
    Document(
        id="repo-2",
        category="repositories",
        title="orders-service — CONTRIBUTING and CI notes",
        content=(
            "Go service for order lifecycle. CI runs integration tests against a "
            "shared Postgres fixture; tests must be transaction-isolated. Deploys "
            "via ArgoCD, canary at 5% for 30 minutes before full rollout."
        ),
        source="repo:orders-service",
        metadata={"language": "go"},
    ),
    Document(
        id="repo-3",
        category="repositories",
        title="web-app — frontend stack overview",
        content=(
            "React Native Web + Vite single-page app. Talks to the API gateway via "
            "WebSocket for agent chat and REST for CRUD. Feature flags served from "
            "LaunchDarkly; SSO login screen is stubbed pending PROJ-151."
        ),
        source="repo:web-app",
        metadata={"language": "typescript"},
    ),
]


def seed(store: BusinessContextStore) -> None:
    store.add_all(SEED_DOCUMENTS)
