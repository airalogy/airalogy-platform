import os
import re
from typing import Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.libs.ai_scope import active_ai_scope


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    APP_ENV: str = "development"
    LOCAL_PREVIEW: bool = False

    @property
    def private_preview(self) -> bool:
        return self.LOCAL_PREVIEW and "_p_" in self.DATABASE_URL.rsplit("/", 1)[-1]

    DATABASE_URL: str
    LEGACY_ACTIVITY_TIME_ZONE: str | None = None
    SECRET_KEY: str
    AES_KEY: str
    AIRALOGY_ENDPOINT: str
    API_ROOT_PATH: str = ""
    PROTOCOL_DIR: str = f"{os.getcwd()}/protocols"
    REDIS_URL: str
    PROTOCOL_RUN_ENV: str = "local"
    AIRALOGY_PROTOCOL_EXECUTOR_NETWORK: str = ""
    AIRALOGY_PROTOCOL_EXECUTOR_IMAGE: str = "airalogy-platform-protocol-executor:local"
    # Record delete safety buffer (days). Non-admins cannot delete records older than this.
    RECORD_DELETE_GRACE_DAYS: int = 7
    # Lab creation limit per user. Set to 0 or a negative value to disable the limit.
    MAX_LABS_PER_USER: int = 3

    # Deployment profile. `single_lab` keeps the shared domain model while
    # changing instance bootstrap, account admission, and navigation defaults.
    DEPLOYMENT_MODE: Literal["community", "single_lab", "single_organization"] = (
        "community"
    )
    LAB_STRUCTURE_MODE: Literal["flat", "structured"] | None = None
    SIGNUP_MODE: Literal["open", "invite_only", "disabled"] | None = None
    DOCUMENTATION_PROFILE: (
        Literal["community", "customer_managed", "vendor_managed"] | None
    ) = None
    DOCUMENTATION_URL: str = ""
    SUPPORT_URL: str = ""
    FEISHU_MEETING_APP_ID: str = ""
    FEISHU_MEETING_APP_SECRET: str = ""
    FEISHU_MEETING_REDIRECT_URI: str = ""
    FEISHU_MEETING_ORGANIZATIONS: str = ""
    SITE_URL: str = "http://localhost"
    # Opaque support identifier. It carries no customer or institution name.
    AIRALOGY_DEPLOYMENT_ID: str = ""
    SINGLE_LAB_UID: str = "main"
    SINGLE_LAB_NAME: str = "Airalogy Lab"
    SINGLE_LAB_DESCRIPTION: str = ""
    SINGLE_LAB_DEFAULT_PROJECT_UID: str = "lab_protocols"
    SINGLE_LAB_DEFAULT_PROJECT_NAME: str = "General"
    # Canonical configuration. Legacy SINGLE_LAB_* remains an explicit alias.
    SINGLE_ORGANIZATION_UID: str | None = None
    SINGLE_ORGANIZATION_NAME: str | None = None
    SINGLE_ORGANIZATION_DESCRIPTION: str | None = None
    SINGLE_ORGANIZATION_DEFAULT_PROJECT_UID: str | None = None
    SINGLE_ORGANIZATION_DEFAULT_PROJECT_NAME: str | None = None
    ORGANIZATION_MAX_UNIT_DEPTH: int = Field(default=10, ge=3, le=32)
    ORGANIZATION_STRUCTURE_MODE: Literal["flat", "structured"] | None = None
    SINGLE_ORGANIZATION_TYPE: (
        Literal["laboratory", "company", "university", "institution", "other"] | None
    ) = None
    INITIAL_ADMIN_TOKEN: str = ""
    INVITATION_TTL_HOURS: int = 168
    PASSWORD_RESET_TTL_MINUTES: int = 60

    # Request bodies can contain passwords and unpublished research records.
    # Keep body logging disabled even in development unless debugging locally.
    LOG_REQUEST_BODIES: bool = False
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    SQL_LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "WARNING"
    LOG_FILE: str = "log/app.log"
    LOG_MAX_BYTES: int = 10 * 1024 * 1024
    LOG_BACKUP_COUNT: int = 5

    # Release-bundled modules allowed by the instance operator; empty disables new kit operations.
    SCENARIO_KIT_MODULES: str = "airalogy.samples,airalogy.records,airalogy.analysis"

    # Chat config
    # None auto-detects AI capability from configured providers. False is an
    # explicit instance-wide kill switch; True still requires a usable provider.
    AI_ENABLED: bool | None = None
    DASHSCOPE_API_KEY: str = ""
    DASHSCOPE_BASE_URL: str = ""
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    ENABLE_GPT_MODEL: bool = False
    # Package mode is the default. External mode uses a separately hosted Aira endpoint.
    AIRA_CALL_MODE: Literal["package", "external"] = "package"

    @field_validator("AIRA_CALL_MODE", mode="before")
    @classmethod
    def normalize_call_mode(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    CHAT_API_ENDPOINT: str = ""
    ORGANIZATION_AI_ALLOWED_BASE_URLS: str = ""
    # Input budget by exact upstream model. Deployments can override or clear the map.
    # Qwen uses the smaller thinking-mode input limit. See the provider links in
    # docs/en/architecture/ai-boundary.md. Unknown model IDs have no inferred limit.
    AIRA_MODEL_WINDOWS: dict[str, dict[str, int]] = {
        "gpt-4.1": {"window": 1047576, "max_input": 1047576, "max_output": 32768, "reserve": 16384},
        "qwen3.5-flash": {"window": 1000000, "max_input": 983616, "max_output": 65536, "reserve": 16384},
        "qwen3.5-plus": {"window": 1000000, "max_input": 983616, "max_output": 65536, "reserve": 16384},
        "qwen3.8-flash": {"window": 1000000, "max_input": 983616, "max_output": 131072, "reserve": 16384},
    }
    CHAT_MODEL_FAST: str = "qwen3.5-flash"
    CHAT_MODEL_ACCURATE: str = "qwen3.5-plus"
    CHAT_MODEL_DEEP: str = "qwen-max"

    AIRALOGY_ENGINE_IMAGE: str = (
        "ghcr.io/airalogy/airalogy-engine:0.19.0@"
        "sha256:3781620f7cb09f52962aaef59c328c6d4551c7b3e19684a2c6b187ad6d24b10a"
    )
    AIRALOGY_ENGINE_DEBUG: bool = False
    AIRALOGY_ENGINE_BOXLITE_HOME: str | None = None

    # Storage config
    STORAGE_BACKEND: Literal["minio", "oss"] = "minio"

    # Minio config
    MINIO_ENDPOINT: str = ""
    MINIO_BUCKET: str = ""
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_PROXY_PATH: str = ""

    # Aliyun OSS config
    OSS_REGION: str = "cn-hangzhou"
    OSS_ENDPOINT: str = ""
    OSS_BUCKET: str = ""
    OSS_ACCESS_KEY_ID: str = ""
    OSS_ACCESS_KEY_SECRET: str = ""
    KNOWLEDGE_PDF_MAX_BYTES: int = 25 * 1024 * 1024
    KNOWLEDGE_USER_STORAGE_QUOTA_BYTES: int = 500 * 1024 * 1024
    KNOWLEDGE_USER_FILE_COUNT_LIMIT: int = 100
    KNOWLEDGE_PREVIEW_TOKEN_TTL_SECONDS: int = 600
    LITERATURE_PROVIDER: Literal["none", "scholar"] = "none"
    SCHOLAR_BASE_URL: str = ""
    SCHOLAR_API_TOKEN: str = ""

    # Research attention is always available in-app. Email is an optional
    # secondary delivery channel and never controls task execution.
    RESEARCH_EMAIL_NOTIFICATIONS_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_ADDRESS: str = ""
    SMTP_SECURITY: Literal["starttls", "ssl", "none"] = "starttls"
    SMTP_TIMEOUT_SECONDS: int = 10

    # Alibaba Cloud SMS config
    # None auto-detects SMS capabilities from the provider settings. False
    # disables the specific capability; True requires a complete provider
    # configuration. Single-Lab never requires SMS signup unless explicitly
    # enabled.
    SMS_LOGIN_ENABLED: bool | None = None
    SMS_SIGNUP_REQUIRED: bool | None = None
    ALIBABA_CLOUD_ACCESS_KEY_ID: str = ""
    ALIBABA_CLOUD_ACCESS_KEY_SECRET: str = ""
    ALIBABA_CLOUD_SMS_SIGN_NAME: str = ""
    ALIBABA_CLOUD_SMS_VERIFY_CODE_TEMPLATE_CODE: str = ""
    ALIBABA_CLOUD_SMS_SENDER_ID: str = ""
    SMS_COUNTRY_CODE_ALLOWLIST: str = ""

    @property
    def sms_country_code_allowlist(self) -> set[str]:
        return {
            country_code.strip().removeprefix("+")
            for country_code in self.SMS_COUNTRY_CODE_ALLOWLIST.split(",")
            if country_code.strip()
        }

    @property
    def sms_provider_missing_fields(self) -> list[str]:
        missing_fields = [
            field_name
            for field_name in (
                "ALIBABA_CLOUD_ACCESS_KEY_ID",
                "ALIBABA_CLOUD_ACCESS_KEY_SECRET",
            )
            if not getattr(self, field_name).strip()
        ]
        country_codes = self.sms_country_code_allowlist
        if not country_codes:
            missing_fields.append("SMS_COUNTRY_CODE_ALLOWLIST")
        if "86" in country_codes:
            for field_name in (
                "ALIBABA_CLOUD_SMS_SIGN_NAME",
                "ALIBABA_CLOUD_SMS_VERIFY_CODE_TEMPLATE_CODE",
            ):
                if not getattr(self, field_name).strip():
                    missing_fields.append(field_name)
        if country_codes - {"86"} and not self.ALIBABA_CLOUD_SMS_SENDER_ID.strip():
            missing_fields.append("ALIBABA_CLOUD_SMS_SENDER_ID")
        return missing_fields

    @property
    def sms_provider_configured(self) -> bool:
        return not self.sms_provider_missing_fields

    @property
    def effective_sms_login_enabled(self) -> bool:
        if self.SMS_LOGIN_ENABLED is False:
            return False
        return self.sms_provider_configured

    @property
    def effective_sms_signup_required(self) -> bool:
        if self.SMS_SIGNUP_REQUIRED is not None:
            return self.SMS_SIGNUP_REQUIRED and self.sms_provider_configured
        if self.is_single_lab:
            return False
        return self.sms_provider_configured

    @property
    def research_email_missing_fields(self) -> list[str]:
        missing = [
            field_name
            for field_name in ("SMTP_HOST", "SMTP_FROM_ADDRESS")
            if not getattr(self, field_name).strip()
        ]
        if bool(self.SMTP_USERNAME.strip()) != bool(self.SMTP_PASSWORD.strip()):
            missing.append(
                "SMTP_PASSWORD" if self.SMTP_USERNAME.strip() else "SMTP_USERNAME"
            )
        return missing

    @property
    def effective_research_email_notifications_enabled(self) -> bool:
        return self.RESEARCH_EMAIL_NOTIFICATIONS_ENABLED and not (
            self.research_email_missing_fields
        )

    # inner api key
    INNER_API_KEY: str = ""

    @property
    def is_single_organization(self) -> bool:
        return self.DEPLOYMENT_MODE in {"single_lab", "single_organization"}

    @property
    def is_single_lab(self) -> bool:
        """Compatibility capability; true for either single-organization profile."""
        return self.is_single_organization

    @property
    def effective_organization_type(self) -> str:
        return self.SINGLE_ORGANIZATION_TYPE or (
            "company" if self.DEPLOYMENT_MODE == "single_organization" else "laboratory"
        )

    @property
    def default_invitation_project_role(self) -> int:
        # New company workspaces default to contributor. Existing lab invitations
        # keep Recorder; no existing membership is changed by this default.
        return 30 if self.DEPLOYMENT_MODE == "single_organization" else 40

    @property
    def effective_lab_structure_mode(self) -> Literal["flat", "structured"]:
        if self.LAB_STRUCTURE_MODE is not None:
            return self.LAB_STRUCTURE_MODE
        return "structured" if self.is_single_lab else "flat"

    @property
    def effective_signup_mode(self) -> Literal["open", "invite_only", "disabled"]:
        if self.SIGNUP_MODE is not None:
            return self.SIGNUP_MODE
        return "invite_only" if self.is_single_lab else "open"

    @property
    def effective_documentation_profile(
        self,
    ) -> Literal["community", "customer_managed", "vendor_managed"]:
        if self.DOCUMENTATION_PROFILE is not None:
            return self.DOCUMENTATION_PROFILE
        return "customer_managed" if self.is_single_lab else "community"

    @property
    def effective_documentation_url(self) -> str:
        if self.DOCUMENTATION_URL.strip():
            return self.DOCUMENTATION_URL.strip()
        return "/docs/"

    @property
    def external_chat_configured(self) -> bool:
        return self.AIRA_CALL_MODE == "external" and bool(
            self.CHAT_API_ENDPOINT.strip()
        )

    @property
    def qwen_chat_configured(self) -> bool:
        scope = active_ai_scope.get()
        if scope:
            return scope.enabled and scope.has_key and scope.model.startswith("qwen")
        return bool(self.DASHSCOPE_API_KEY.strip()) or self.external_chat_configured

    @property
    def gpt_chat_configured(self) -> bool:
        scope = active_ai_scope.get()
        if scope:
            return scope.enabled and scope.has_key and scope.model.startswith("gpt-")
        return self.ENABLE_GPT_MODEL and (
            bool(self.OPENAI_API_KEY.strip()) or self.external_chat_configured
        )

    @property
    def instance_ai_enabled(self) -> bool:
        return self.AI_ENABLED is not False and bool(
            self.DASHSCOPE_API_KEY.strip() or self.external_chat_configured
            or (self.ENABLE_GPT_MODEL and self.OPENAI_API_KEY.strip())
        )

    @property
    def effective_ai_enabled(self) -> bool:
        if self.AI_ENABLED is False:
            return False
        return self.qwen_chat_configured or self.gpt_chat_configured

    @property
    def effective_embeddings_enabled(self) -> bool:
        # Existing indexes use Qwen v4. An OpenAI chat key does not authorize
        # switching vector spaces; keyword search remains available instead.
        scope = active_ai_scope.get()
        return self.effective_ai_enabled and self.qwen_chat_configured and (not scope or scope.supports_embeddings)

    @field_validator("LEGACY_ACTIVITY_TIME_ZONE")
    @classmethod
    def validate_activity_zone(cls, zone):
        if zone is not None:
            try:
                ZoneInfo(zone)
            except (ValueError, ZoneInfoNotFoundError):
                raise ValueError("Use an IANA zone for LEGACY_ACTIVITY_TIME_ZONE") from None
        return zone

    @model_validator(mode="before")
    @classmethod
    def resolve_organization_settings(cls, values):
        values = dict(values)
        defaults = {
            "UID": "main",
            "NAME": "Airalogy Organization",
            "DESCRIPTION": "",
            "DEFAULT_PROJECT_UID": "workspace",
            "DEFAULT_PROJECT_NAME": "General",
        }
        for suffix, default in defaults.items():
            current, legacy = f"SINGLE_ORGANIZATION_{suffix}", f"SINGLE_LAB_{suffix}"
            new_value, old_value = values.get(current), values.get(legacy)
            if (
                new_value is not None
                and old_value is not None
                and new_value != old_value
            ):
                raise ValueError(
                    f"{current} conflicts with {legacy}; configure only one name or identical values"
                )
            resolved = new_value if new_value is not None else old_value
            if resolved is None:
                resolved = (
                    default
                    if values.get("DEPLOYMENT_MODE") == "single_organization"
                    else cls.model_fields[legacy].default
                )
            values[current] = values[legacy] = resolved
        current, legacy = (
            values.get("ORGANIZATION_STRUCTURE_MODE"),
            values.get("LAB_STRUCTURE_MODE"),
        )
        if current is not None and legacy is not None and current != legacy:
            raise ValueError(
                "ORGANIZATION_STRUCTURE_MODE conflicts with LAB_STRUCTURE_MODE"
            )
        values["ORGANIZATION_STRUCTURE_MODE"] = values["LAB_STRUCTURE_MODE"] = (
            current or legacy
        )
        return values

    @model_validator(mode="after")
    def validate_deployment_settings(self) -> "Settings":
        uid_pattern = re.compile(r"^[a-z][a-z0-9_]{2,31}$")
        if self.is_single_lab and not uid_pattern.fullmatch(self.SINGLE_LAB_UID):
            raise ValueError(
                "SINGLE_LAB_UID must start with a letter and contain 3-32 "
                "lowercase letters, numbers, or underscores"
            )
        if self.is_single_lab and not uid_pattern.fullmatch(
            self.SINGLE_LAB_DEFAULT_PROJECT_UID
        ):
            raise ValueError(
                "SINGLE_LAB_DEFAULT_PROJECT_UID must start with a letter and "
                "contain 3-32 lowercase letters, numbers, or underscores"
            )
        if self.is_single_lab and not self.SINGLE_LAB_NAME.strip():
            raise ValueError("SINGLE_LAB_NAME must not be empty")
        if self.AIRALOGY_DEPLOYMENT_ID and not re.fullmatch(
            r"dep_[0-9a-f]{32}", self.AIRALOGY_DEPLOYMENT_ID
        ):
            raise ValueError("AIRALOGY_DEPLOYMENT_ID must be an opaque dep_ identifier")

        if self.INVITATION_TTL_HOURS <= 0:
            raise ValueError("INVITATION_TTL_HOURS must be positive")
        if self.PASSWORD_RESET_TTL_MINUTES <= 0:
            raise ValueError("PASSWORD_RESET_TTL_MINUTES must be positive")
        if self.LOG_MAX_BYTES <= 0:
            raise ValueError("LOG_MAX_BYTES must be positive")
        if self.LOG_BACKUP_COUNT <= 0:
            raise ValueError("LOG_BACKUP_COUNT must be positive")
        if not 1 <= self.SMTP_PORT <= 65535:
            raise ValueError("SMTP_PORT must be between 1 and 65535")
        if self.SMTP_TIMEOUT_SECONDS <= 0:
            raise ValueError("SMTP_TIMEOUT_SECONDS must be positive")

        if (
            self.ENABLE_GPT_MODEL
            and not self.OPENAI_API_KEY.strip()
            and not self.external_chat_configured
        ):
            raise ValueError(
                "ENABLE_GPT_MODEL requires OPENAI_API_KEY or an external "
                "Aira endpoint"
            )
        if self.AI_ENABLED is True and not self.effective_ai_enabled:
            raise ValueError(
                "AI_ENABLED requires DASHSCOPE_API_KEY, an enabled OpenAI model, "
                "or an external Aira endpoint"
            )
        if self.SMS_LOGIN_ENABLED is True and not self.sms_provider_configured:
            raise ValueError(
                "SMS_LOGIN_ENABLED=true requires complete SMS provider "
                "configuration; missing: " + ", ".join(self.sms_provider_missing_fields)
            )
        if self.SMS_SIGNUP_REQUIRED is True and not self.sms_provider_configured:
            raise ValueError(
                "SMS_SIGNUP_REQUIRED=true requires complete SMS provider "
                "configuration; missing: " + ", ".join(self.sms_provider_missing_fields)
            )
        if (
            self.RESEARCH_EMAIL_NOTIFICATIONS_ENABLED
            and self.research_email_missing_fields
        ):
            raise ValueError(
                "RESEARCH_EMAIL_NOTIFICATIONS_ENABLED=true requires complete SMTP "
                "configuration; missing: "
                + ", ".join(self.research_email_missing_fields)
            )

        parsed_site_url = urlparse(self.SITE_URL)
        if (
            parsed_site_url.scheme not in {"http", "https"}
            or not parsed_site_url.netloc
        ):
            raise ValueError("SITE_URL must be an absolute HTTP(S) origin")

        if self.APP_ENV == "production":
            insecure_values = {
                "change-me-community-secret-key",
                "change-me-inner-api-key",
                "airalogy",
                "airalogy-minio-password",
            }
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY in insecure_values:
                raise ValueError(
                    "SECRET_KEY must be a non-default value with at least 32 characters"
                )
            if not re.fullmatch(r"[0-9a-fA-F]{64}", self.AES_KEY):
                raise ValueError(
                    "AES_KEY must be a 64-character hexadecimal AES-256 key"
                )
            if set(self.AES_KEY) == {"0"}:
                raise ValueError("AES_KEY must not use the example all-zero value")
            if len(self.INNER_API_KEY) < 32 or self.INNER_API_KEY in insecure_values:
                raise ValueError(
                    "INNER_API_KEY must be a non-default value with at least 32 characters"
                )
            if "airalogy:airalogy@" in self.DATABASE_URL:
                raise ValueError(
                    "DATABASE_URL must not use the example database password"
                )
            if self.STORAGE_BACKEND == "minio":
                if not self.MINIO_ENDPOINT or not self.MINIO_BUCKET:
                    raise ValueError("MinIO endpoint and bucket are required")
                if len(self.MINIO_ACCESS_KEY) < 8:
                    raise ValueError(
                        "MINIO_ACCESS_KEY must contain at least 8 characters"
                    )
                if (
                    len(self.MINIO_SECRET_KEY) < 16
                    or self.MINIO_SECRET_KEY in insecure_values
                ):
                    raise ValueError(
                        "MINIO_SECRET_KEY must be a non-default value with at least 16 characters"
                    )
            elif self.STORAGE_BACKEND == "oss":
                if not all(
                    [
                        self.OSS_ENDPOINT,
                        self.OSS_BUCKET,
                        self.OSS_ACCESS_KEY_ID,
                        self.OSS_ACCESS_KEY_SECRET,
                    ]
                ):
                    raise ValueError("OSS storage settings are incomplete")
            if self.is_single_lab and (
                len(self.INITIAL_ADMIN_TOKEN) < 32
                or self.INITIAL_ADMIN_TOKEN in insecure_values
            ):
                raise ValueError(
                    "INITIAL_ADMIN_TOKEN must be a non-default value with at least "
                    "32 characters in production single-Lab deployments"
                )
            if parsed_site_url.scheme != "https" and parsed_site_url.hostname not in {
                "localhost",
                "127.0.0.1",
                "::1",
            }:
                raise ValueError(
                    "SITE_URL must use HTTPS for non-local production hosts"
                )
            if (
                self.RESEARCH_EMAIL_NOTIFICATIONS_ENABLED
                and self.SMTP_SECURITY == "none"
                and parsed_site_url.hostname not in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError(
                    "SMTP_SECURITY=none is not allowed for non-local production hosts"
                )
        return self


class ProdSettings(Settings):
    APP_ENV: str = "production"


def load_runtime_settings() -> Settings:
    if os.getenv("LOCAL_PREVIEW") == "1":
        # Alembic and the reload child import this before constructing engines.
        # Reject URL parameters, alternate hosts, Unix sockets and database names.
        patterns = {
            "DATABASE_URL": r"postgresql\+asyncpg://preview:[a-f0-9]{64}@127\.0\.0\.1:55472/preview_[a-f0-9]{16}_(?:p_)?[a-f0-9]{12}",
            "REDIS_URL": r"redis://:[a-f0-9]{64}@127\.0\.0\.1:56472/0",
            "MINIO_ENDPOINT": r"127\.0\.0\.1:59472",
            "MINIO_BUCKET": r"preview-[a-f0-9]{16}-(?:p-)?[a-f0-9]{12}",
        }
        if any(not re.fullmatch(pattern, os.getenv(name, "")) for name, pattern in patterns.items()):
            raise RuntimeError("Refusing non-preview storage configuration")
        database = os.environ["DATABASE_URL"].rsplit("/", 1)[-1]
        if database.replace("_", "-") != os.environ["MINIO_BUCKET"]:
            raise RuntimeError("Mismatched preview storage")
        if os.getenv("APP_ENV") != "development" or os.getenv("STORAGE_BACKEND") != "minio":
            raise RuntimeError("Invalid local preview mode")
        # Allow only a model configured by the owner of this local copy. Never
        # inherit workstation credentials, endpoints or a production .env file.
        allow_org_ai = (
            "_p_" in database
            and os.getenv("SIGNUP_MODE") == "disabled"
            and os.getenv("LOCAL_PREVIEW_ORGANIZATION_AI") == "1"
            and not os.getenv("AI_ENABLED")
        )
        return Settings(
            _env_file=None,
            AI_ENABLED=None if allow_org_ai else False,
            DASHSCOPE_API_KEY="", DASHSCOPE_BASE_URL="",
            OPENAI_API_KEY="", OPENAI_BASE_URL="", ENABLE_GPT_MODEL=False,
            AIRA_CALL_MODE="package", CHAT_API_ENDPOINT="",
            ORGANIZATION_AI_ALLOWED_BASE_URLS="",
            SMS_LOGIN_ENABLED=False,
            RESEARCH_EMAIL_NOTIFICATIONS_ENABLED=False,
        )
    cls = ProdSettings if os.getenv("APP_ENV") == "production" else Settings
    return cls(LOCAL_PREVIEW=False)


config = load_runtime_settings()
