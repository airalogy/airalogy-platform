import asyncio
import logging
import logging.config
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import ORJSONResponse

# from rich.logging import RichHandler
from sqlalchemy.exc import SQLAlchemyError

from app.config import config
from app.libs.external_request_boundary import ExternalRequestBoundary, is_external_path
from app.libs.protocol_agent import close_protocol_engine_pool
from app.libs.request_context import request_id_var
from app.libs.safe_logging import (
    safe_json_body,
    safe_path,
    safe_query_string,
    safe_request_target,
)
from app.services.model_usage import (
    clear_platform_usage_tracking,
    configure_platform_usage_tracking,
)
from app.services.document_edit_drafts import run_draft_cleanup
from app.services.resource_job_worker import run_persistent_job_worker

from .access import router as access_router
from .aira_imports import router as aira_imports_router
from .aira_memory import router as aira_memory_router
from .aira_skills import router as aira_skills_router
from .airalogy_api import router as airalogy_router
from .airalogy_files import router as airalogy_files_router
from .analyses import router as analyses_router
from .analysis_ai import router as analysis_ai_router
from .analysis_compute import router as analysis_compute_router
from .analysis_protocol_drafts import router as analysis_protocol_drafts_router
from .analysis_publications import router as analysis_publications_router
from .answers import router as answers_router
from .attachments import router as attachments_router
from .chats import router as chats_router
from .document_templates import router as document_templates_router
from .editor import router as editor_router
from .external_access import mcp_router
from .external_access import router as external_access_router
from .external_oauth import discovery as external_oauth_discovery
from .external_oauth import router as external_oauth_router
from .groups import router as groups_router
from .health import router as health_router
from .hub import router as hub_router
from .instance import router as instance_router
from .instance_backup import router as instance_backup_router
from .instrument_activations import router as instrument_activations_router
from .instrument_authoring import router as instrument_authoring_router
from .instrument_exploration import router as instrument_exploration_router
from .instrument_installations import router as instrument_installations_router
from .instrument_integrations import router as instrument_integrations_router
from .instrument_outputs import router as instrument_outputs_router
from .instrument_packages import router as instrument_packages_router
from .instrument_pairings import router as instrument_pairings_router
from .instrument_qualifications import router as instrument_qualifications_router
from .instrument_surveys import router as instrument_surveys_router
from .knowledge import router as knowledge_router
from .labs import router as labs_router
from .login import router as login_router
from .meeting_rooms import router as meeting_rooms_router
from .meetings import router as meetings_router
from .feishu_meetings import router as feishu_meetings_router
from .meeting_workspace import router as meeting_workspace_router
from .meeting_sources import router as meeting_sources_router
from .activity_review import router as activity_review_router
from .aira_drafts import router as aira_drafts_router
from .aira_tool_history import router as aira_tool_history_router
from .my_work import router as my_work_router
from .personal_events import router as personal_events_router
from .oauth import router as oauth_router
from .organizations import router as organizations_router
from .pinned_items import router as pinned_items_router
from .project_analyses import router as project_analyses_router
from .project_groups import router as project_groups_router
from .project_guests import router as project_guests_router
from .organization_finance import router as organization_finance_router
from .project_operations import router as project_operations_router
from .project_people import router as project_people_router
from .project_work import router as project_work_router
from .work_planning import router as planning_router
from .organization_procurement import router as procurement_router
from .recording_drafts import router as recording_draft_router
from .projects import router as projects_router
from .protocol_folders import router as protocol_folders_router
from .protocol_ratings import router as protocol_ratings_router
from .protocol_users import router as protocol_users_router
from .protocol_versions import router as protocol_versions_router
from .workspace_sharing import router as sharing_router
from .protocols import router as protocols_router
from .questions import router as questions_router
from .record_exports import router as record_exports_router
from .records import router as records_router
from .research_actions import router as research_actions_router
from .research_assets import router as research_assets_router
from .research_autonomy_policies import router as research_autonomy_policies_router
from .research_budget import router as research_budget_router
from .research_capabilities import router as research_capabilities_router
from .research_compute import router as research_compute_router
from .research_compute_jobs import router as research_compute_jobs_router
from .research_compute_jobs import (
    runtime_router as research_compute_jobs_runtime_router,
)
from .research_compute_runners import router as research_compute_runners_router
from .research_compute_runners import runtime_router as research_compute_runtime_router
from .research_documents import router as research_documents_router
from .document_writing import router as document_writing_router
from .survey_notes import router as survey_notes_router
from .research_executor_bindings import router as research_executor_bindings_router
from .research_human_executors import router as research_human_executors_router
from .research_instrument_gateways import router as research_instrument_gateways_router
from .research_instrument_jobs import (
    gateway_router as research_instrument_runtime_router,
)
from .research_instrument_jobs import router as research_instrument_jobs_router
from .research_log import router as research_log_router
from .research_materials import router as research_materials_router
from .research_notifications import router as research_notifications_router
from .research_resources import router as research_resources_router
from .research_result_packages import router as research_result_packages_router
from .research_service_jobs import router as research_service_jobs_router
from .research_services import router as research_services_router
from .research_tasks import (
    approvals_router as research_approvals_router,
)
from .research_tasks import (
    router as research_tasks_router,
)
from .research_tasks import (
    work_items_router as research_work_items_router,
)
from .resources import router as resources_router
from .inventory_views import router as inventory_views_router
from .scenario_kits import router as scenario_kits_router
from .schema_governance import router as schema_governance_router
from .search import router as search_router
from .seo import router as seo_router
from .stars import router as stars_router
from .system import router as system_router
from .user_aliases import router as user_aliases_router
from .users import router as users_router
from .workflow import router as workflow_router
from .workflow_analysis_methods import router as workflow_analysis_methods_router
from .workflow_conversions import router as workflow_conversions_router
from .workflow_definitions import router as workflow_definitions_router
from .workflow_files import router as workflow_files_router
from .workspace import router as workspace_router

if config.APP_ENV != "production" and not config.private_preview:
    from .dev_fixtures import router as dev_fixtures_router

log_path = Path(config.LOG_FILE)
log_path.parent.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_platform_usage_tracking()
    resource_job_stop = asyncio.Event()
    draft_task = None if config.LOCAL_PREVIEW else asyncio.create_task(
        run_draft_cleanup(resource_job_stop), name="document-draft-cleanup"
    )
    resource_job_task = None if config.LOCAL_PREVIEW else asyncio.create_task(
        run_persistent_job_worker(resource_job_stop),
        name="resource-governance-jobs",
    )
    try:
        yield
    finally:
        resource_job_stop.set()
        if draft_task is not None:
            await draft_task
        if resource_job_task is not None:
            await resource_job_task
        clear_platform_usage_tracking()
        await close_protocol_engine_pool()


app = FastAPI(
    default_response_class=ORJSONResponse,
    root_path=config.API_ROOT_PATH,
    lifespan=lifespan,
)


# 自定义一个 Filter，为所有日志记录添加 request_id
class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_var.get()
        return True


class RedactAccessLogFilter(logging.Filter):
    def filter(self, record):
        if record.name == "uvicorn.access" and isinstance(record.args, tuple):
            args = list(record.args)
            if len(args) >= 3:
                args[2] = safe_request_target(str(args[2]))
                record.args = tuple(args)
        return True


LOGGING_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id_filter": {
            "()": RequestIdFilter,
        },
        "redact_access_log_filter": {
            "()": RedactAccessLogFilter,
        },
    },
    "formatters": {
        # 文件日志格式化器
        "file_formatter": {
            "format": "%(asctime)s - %(levelname)s - [%(request_id)s] - %(message)s",
        },
        # 控制台日志使用 rich 默认格式，更美观
        "console_formatter": {
            "format": "%(asctime)s - [%(request_id)s] - %(message)s",
        },
    },
    "handlers": {
        # 控制台处理器，使用 rich 实现语法高亮
        "console": {
            "class": "rich.logging.RichHandler",
            "formatter": "console_formatter",
            "level": config.LOG_LEVEL,
            "filters": ["request_id_filter", "redact_access_log_filter"],
            "rich_tracebacks": True,  # 开启漂亮的 Traceback
            "tracebacks_show_locals": False,
        },
        # 文件处理器，将日志写入文件
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "formatter": "file_formatter",
            "filename": str(log_path),
            "level": config.LOG_LEVEL,
            "filters": ["request_id_filter", "redact_access_log_filter"],
            "maxBytes": config.LOG_MAX_BYTES,
            "backupCount": config.LOG_BACKUP_COUNT,
            "encoding": "utf-8",
        },
    },
    "loggers": {
        # uvicorn 访问日志
        "uvicorn.access": {
            "handlers": ["console", "file"],
            "level": config.LOG_LEVEL,
            "propagate": False,
        },
        # uvicorn 错误日志
        "uvicorn.error": {
            "handlers": ["console", "file"],
            "level": config.LOG_LEVEL,
            "propagate": False,
        },
        # sqlalchemy 引擎日志
        "sqlalchemy.engine": {
            "handlers": ["console", "file"],
            "level": config.SQL_LOG_LEVEL,
            "propagate": False,
        },
        # 应用自身的日志
        "app": {
            "handlers": ["console", "file"],
            "level": config.LOG_LEVEL,
            "propagate": False,
        },
    },
}

# 应用日志配置
logging.config.dictConfig(LOGGING_CONFIG)
# 获取我们应用自己的 logger
logger = logging.getLogger("app")


@app.middleware("http")
async def logger_middleware(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request_id_var.set(request_id)
    request.state.request_id = request_id
    body = ""
    if (
        config.LOG_REQUEST_BODIES
        and "/organization-finance/" not in request.url.path
        and "/recording-drafts" not in request.url.path
        and "/organization-procurement/" not in request.url.path
        and not any(part in request.url.path for part in ("/meeting-integrations/", "/meetings", "/meeting-workspace/"))
        and "/ai-settings" not in request.url.path
        and not request.url.path.startswith("/analysis-protocol-drafts")
        and not is_external_path(request.url.path)
        and request.headers.get("content-type", "").startswith("application/json")
    ):
        # Protocol drafts carry unpublished scientific text and signed preview
        # receipts. Opt-in diagnostic body logging must not copy those assets.
        request_body = await request.body()
        body = safe_json_body(request_body)

    log = f"{request.method} {safe_path(request['path'])}"
    query = safe_query_string(str(request.query_params))
    if query:
        log += f" query: {query}"
    if body != "":
        log += f" body: {body}"
    logger.info(log)
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(request: Request, exc: SQLAlchemyError):
    if config.private_preview or is_external_path(request.url.path) or any(path in request.url.path for path in ("/organization-finance/", "/recording-drafts", "/organization-procurement/", "/meeting-integrations/", "/meetings", "/meeting-workspace/")):
        logger.error("Restricted request database failure: %s", type(exc).__name__)
        return ORJSONResponse(
            status_code=500,
            content={
                "detail": {
                    "code": "internal_server_error",
                    "request_id": request.state.request_id,
                }
            },
        )
    logger.exception("Database request failed")
    request_id = getattr(request.state, "request_id", None) or request_id_var.get()
    detail: dict[str, object] = {
        "code": "internal_server_error",
        "message": "The server could not complete this request.",
        "request_id": request_id,
    }
    if config.APP_ENV != "production":
        detail["debug"] = {
            "exception": type(exc).__name__,
            "message": repr(exc),
        }
    headers = {"X-Request-ID": request_id} if request_id else None
    return ORJSONResponse(status_code=500, content={"detail": detail}, headers=headers)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if config.private_preview or is_external_path(request.url.path):
        logger.error("External request failure: %s", type(exc).__name__)
    else:
        logger.exception("Unhandled request failed")
    request_id = getattr(request.state, "request_id", None) or request_id_var.get()
    detail = {
        "code": "internal_server_error",
        "message": "The server could not complete this request.",
        "request_id": request_id,
    }
    headers = {"X-Request-ID": request_id} if request_id else None
    return ORJSONResponse(status_code=500, content={"detail": detail}, headers=headers)


app.include_router(login_router)
app.include_router(analysis_protocol_drafts_router)
app.include_router(access_router)
app.include_router(instance_router)
app.include_router(instance_backup_router)
app.include_router(project_guests_router)
app.include_router(health_router)
app.include_router(system_router)
app.include_router(oauth_router)
app.include_router(external_access_router)
app.include_router(external_oauth_router)
app.include_router(external_oauth_discovery)
app.include_router(mcp_router)
app.add_middleware(ExternalRequestBoundary)
app.include_router(attachments_router)
app.include_router(users_router)
app.include_router(labs_router)
app.include_router(organizations_router)
app.include_router(projects_router)
app.include_router(project_people_router)
app.include_router(project_operations_router)
app.include_router(organization_finance_router)
app.include_router(planning_router)
app.include_router(procurement_router)
app.include_router(recording_draft_router)
app.include_router(project_work_router)
app.include_router(feishu_meetings_router)
app.include_router(meeting_rooms_router)
app.include_router(meetings_router)
app.include_router(meeting_workspace_router)
app.include_router(meeting_sources_router)
app.include_router(my_work_router)
app.include_router(personal_events_router)
app.include_router(aira_skills_router)
app.include_router(activity_review_router)
app.include_router(aira_tool_history_router)
app.include_router(aira_drafts_router)
app.include_router(groups_router)
app.include_router(sharing_router)
app.include_router(protocols_router)
app.include_router(protocol_ratings_router)
app.include_router(protocol_versions_router)
app.include_router(records_router)
app.include_router(record_exports_router)
app.include_router(analyses_router)
app.include_router(project_analyses_router)
app.include_router(analysis_ai_router)
app.include_router(analysis_compute_router)
app.include_router(analysis_publications_router)
app.include_router(research_tasks_router)
app.include_router(research_work_items_router)
app.include_router(research_approvals_router)
app.include_router(research_log_router)
app.include_router(research_notifications_router)
app.include_router(research_assets_router)
app.include_router(research_capabilities_router)
app.include_router(research_compute_router)
app.include_router(research_compute_runners_router)
app.include_router(research_compute_runtime_router)
app.include_router(research_compute_jobs_router)
app.include_router(research_compute_jobs_runtime_router)
app.include_router(research_executor_bindings_router)
app.include_router(research_human_executors_router)
app.include_router(research_instrument_gateways_router)
app.include_router(instrument_integrations_router)
app.include_router(instrument_pairings_router)
app.include_router(instrument_packages_router)
app.include_router(instrument_installations_router)
app.include_router(instrument_qualifications_router)
app.include_router(instrument_activations_router)
app.include_router(instrument_outputs_router)
app.include_router(instrument_authoring_router)
app.include_router(instrument_exploration_router)
app.include_router(instrument_surveys_router)
app.include_router(research_instrument_jobs_router)
app.include_router(research_instrument_runtime_router)
app.include_router(research_actions_router)
app.include_router(research_autonomy_policies_router)
app.include_router(research_budget_router)
app.include_router(research_result_packages_router)
app.include_router(research_resources_router)
app.include_router(research_services_router)
app.include_router(research_service_jobs_router)
app.include_router(knowledge_router)
app.include_router(research_documents_router)
app.include_router(survey_notes_router)
app.include_router(document_writing_router)
app.include_router(workspace_router)
app.include_router(document_templates_router)
app.include_router(research_materials_router)
app.include_router(resources_router)
app.include_router(inventory_views_router)
app.include_router(scenario_kits_router)
app.include_router(airalogy_files_router)
app.include_router(airalogy_router)
app.include_router(aira_imports_router)
app.include_router(questions_router)
app.include_router(answers_router)
app.include_router(search_router)
app.include_router(schema_governance_router)
app.include_router(seo_router)
app.include_router(chats_router)
app.include_router(editor_router)
app.include_router(hub_router)
app.include_router(stars_router)
app.include_router(user_aliases_router)
app.include_router(project_groups_router)
app.include_router(protocol_users_router)
app.include_router(pinned_items_router)
app.include_router(protocol_folders_router)
app.include_router(workflow_router)
app.include_router(workflow_conversions_router)
app.include_router(workflow_definitions_router)
app.include_router(workflow_analysis_methods_router)
app.include_router(workflow_files_router)

if config.APP_ENV != "production" and not config.private_preview:
    app.include_router(dev_fixtures_router)

app.include_router(aira_memory_router)
