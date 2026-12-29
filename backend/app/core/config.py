import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Reads from environment / .env."""

    model_config = SettingsConfigDict(
        # Absolute paths, so the start folder does not change which database is
        # used. The later file wins: backend/.env overrides the root .env.
        env_file=(_BACKEND_DIR.parent / ".env", _BACKEND_DIR / ".env"),
        case_sensitive=False,
        extra="ignore",
    )

    DATABASE_URL: str = (
        "postgresql://placeholder:placeholder@ep-placeholder.region.aws.neon.tech/neondb?sslmode=require"
    )
    JWT_SECRET: str = "local-dev-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Environment: "development" (default) or "production". In production every
    # dev-only shortcut below is ignored, whatever its value.
    ENVIRONMENT: str = "development"
    CORS_ORIGINS: str = "http://localhost:5173"

    # DEV ONLY: skip the login screen. When on, every API request is treated as
    # the DEV_BYPASS_EMAIL account (leave blank to auto-pick the first
    # government, university_admin, faculty, industry, citizen or student user).
    # Set back to False (and VITE_DEV_BYPASS_AUTH=false in the frontend) to
    # restore the login flow. Ignored when ENVIRONMENT=production.
    DEV_BYPASS_AUTH: bool = False
    DEV_BYPASS_EMAIL: str = ""

    # AI / LLM (pluggable). Leave CLOUDFLARE_* empty to use the built-in heuristic engine.
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_AI_API_KEY: str = ""
    CLOUDFLARE_AI_MODEL: str = "@cf/meta/llama-3.1-8b-instruct"
    DUPLICATE_THRESHOLD: float = 0.6

    # Audience routing of citizen problems (OpenRouter Decisions API). Without a
    # key, or below the minimum confidence, government chooses the route.
    OPENROUTER_API_KEY: str = ""
    ROUTE_MODEL: str = "perplexity/pplx-decider-v1.3:free"
    ROUTE_MIN_CONFIDENCE: float = 0.70
    ROUTE_TIMEOUT: float = 10.0  # seconds

    # Grievance SLA: hours allowed before the assigned office is overdue, by priority.
    SLA_HOURS_CRITICAL: int = 4
    SLA_HOURS_HIGH: int = 24
    SLA_HOURS_MEDIUM: int = 72
    SLA_HOURS_LOW: int = 168
    # How often overdue complaints are moved up an office. 0 = off.
    AUTO_ESCALATE_MINUTES: int = 30

    # Phase 2: LoRA fine-tune inference (Cloudflare BYO LoRA or Modal fallback).
    # Disabled unless fully set. Shadow mode runs LoRA alongside the baseline and
    # logs disagreements without changing user-visible results.
    LORA_PROVIDER: str = "off"  # cloudflare | modal | off
    CLOUDFLARE_LORA_MODEL: str = "@cf/mistralai/mistral-7b-instruct-v0.2-lora"
    CLOUDFLARE_LORA_FINETUNE: str = ""  # finetune name or id (e.g. jharkhand-classifier)
    LORA_SHADOW_MODE: bool = True  # True = log-only; False = cut over (LoRA wins)
    MODAL_ENDPOINT: str = ""  # e.g. https://<workspace>--lora-classify.modal.run
    MODAL_API_KEY: str = ""
    CLASSIFY_TIMEOUT: int = 15  # seconds per remote classify call (LoRA/Modal)
    LOCAL_MIN_CONFIDENCE: float = 0.35  # below this, local sklearn defers to LLM/heuristic

    # Email OTP (Google SMTP). Paste your sender address + app password below to
    # enable real email sending. When EMAIL_USER/EMAIL_PASS are empty, OTP codes are
    # printed to the server console (dev mode) so the flow is testable without creds.
    # Public base URL of the frontend, used in emails & notification deep-links.
    # Set to your deployed origin (e.g. https://socio-portal.vercel.app) in
    # production so links aren't localhost.
    PUBLIC_BASE_URL: str = "http://localhost:5173"
    EMAIL_HOST: str = "smtp.gmail.com"
    EMAIL_PORT: int = 587
    EMAIL_USER: str = ""  # sender Gmail address, e.g. you@gmail.com
    EMAIL_PASS: str = ""  # Gmail app password (NOT your normal password)
    EMAIL_FROM_NAME: str = "Socio Connect"
    # Comma-separated e-mail addresses of the people who approve colleges the registry could not confirm by domain.
    PLATFORM_REVIEWER_EMAILS: str = ""
    # The state the college search and the sign-up form start with. Other states are just data.
    DEFAULT_STATE: str = "Tamil Nadu"
    # The shared password the seed scripts gave district/office logins. In production, anyone still using it
    # must choose their own at sign-in.
    SEED_SHARED_PASSWORD: str = "Test@1234"
    OTP_TTL_SECONDS: int = 300
    OTP_LENGTH: int = 6
    EMAIL_VERIFICATION_REQUIRED: bool = False

    # Gmail API (OAuth2) delivery — preferred over SMTP. Run once:
    #   python -m app.services.gmail_api url   (then ... exchange <code>)
    # and paste the resulting refresh token + sender address below.
    GMAIL_CLIENT_ID: str = ""
    GMAIL_CLIENT_SECRET: str = ""
    GMAIL_REFRESH_TOKEN: str = ""
    GMAIL_SENDER: str = ""  # Gmail account that granted consent (mail is sent as this account)

    # Resend HTTP API (preferred on Render — port 443, SMTP is blocked).
    # Get a key at https://resend.com/api-keys. Without a verified domain,
    # Resend only delivers to your own account email; verify a domain in the
    # Resend dashboard for production delivery to all users.
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "onboarding@resend.dev"

    # Evidence file storage: "local" writes to backend/uploads/ (served at
    # /uploads/...), "s3" uploads to any S3-compatible bucket — AWS S3,
    # Cloudflare R2, Backblaze B2, Supabase Storage, or self-hosted MinIO.
    STORAGE_BACKEND: str = "local"
    S3_ENDPOINT_URL: str = ""  # empty = AWS S3; e.g. https://<acct>.r2.cloudflarestorage.com for R2
    S3_REGION: str = "auto"  # "auto" works for R2/MinIO; e.g. us-east-1 for AWS
    S3_BUCKET: str = ""
    S3_ACCESS_KEY: str = ""
    S3_SECRET_KEY: str = ""
    S3_PUBLIC_BASE_URL: str = ""  # e.g. https://pub-<id>.r2.dev or your CDN; empty = auto AWS URL

    # WhatsApp bot: shared secret (32+ chars) that signs the bot's requests to
    # /api/v1/whatsapp. Leave empty to turn those endpoints off.
    WHATSAPP_BOT_SECRET: str = ""
    # Where status changes of WhatsApp reports are pushed, so the reporter gets a message.
    WHATSAPP_BOT_URL: str = "https://whatsapp-bot.dilipvenkat2006.workers.dev"
    # Field staff "work done" photos must prove where they were taken (photo + current location, or a
    # photo sent as a document with GPS) for these complaint categories; "*" = all, "" = none.
    GEO_PHOTO_CATEGORIES: str = "transportation,water_sanitation,waste_management,energy_environment,public_safety,housing_urban"
    GEO_PHOTO_MAX_METERS: int = 1000  # how far from the complaint's map point the photo may be

    @property
    def ai_enabled(self) -> bool:
        return bool(self.CLOUDFLARE_ACCOUNT_ID and self.CLOUDFLARE_AI_API_KEY)

    @property
    def lora_enabled(self) -> bool:
        """LoRA path active? Requires provider + finetune (cloudflare) or endpoint (modal)."""
        if self.LORA_PROVIDER.strip().lower() in ("", "off"):
            return False
        if self.LORA_PROVIDER.strip().lower() == "modal":
            return bool(self.MODAL_ENDPOINT)
        return bool(self.ai_enabled and self.CLOUDFLARE_LORA_FINETUNE)

    @property
    def reviewer_emails(self) -> set:
        return {e.strip().lower() for e in self.PLATFORM_REVIEWER_EMAILS.split(",") if e.strip()}

    @property
    def email_configured(self) -> bool:
        return (
            self.resend_configured
            or self.gmail_configured
            or bool(self.EMAIL_USER and self.EMAIL_PASS)
        )

    @property
    def resend_configured(self) -> bool:
        return bool(self.RESEND_API_KEY.strip())

    @property
    def gmail_configured(self) -> bool:
        return bool(
            self.GMAIL_CLIENT_ID
            and self.GMAIL_CLIENT_SECRET
            and self.GMAIL_REFRESH_TOKEN
            and self.GMAIL_SENDER
        )

    @property
    def sender_address(self) -> str:
        """Sender address for the active email path (Gmail API preferred)."""
        if self.gmail_configured:
            return self.GMAIL_SENDER
        return self.EMAIL_USER

    @property
    def storage_is_s3(self) -> bool:
        return self.STORAGE_BACKEND.strip().lower() == "s3"

    @property
    def s3_configured(self) -> bool:
        return bool(self.S3_BUCKET and self.S3_ACCESS_KEY and self.S3_SECRET_KEY)

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        env = self.ENVIRONMENT.strip().lower()
        if env in ("production", "prod"):
            return True
        # Render sets RENDER=true on every service.
        if os.environ.get("RENDER", "").strip().lower() == "true":
            return True
        # Vercel sets VERCEL_ENV=production on production deployments.
        return os.environ.get("VERCEL_ENV", "").strip().lower() == "production"

    @property
    def dev_bypass_active(self) -> bool:
        """True only when DEV_BYPASS_AUTH is on outside production."""
        return bool(self.DEV_BYPASS_AUTH) and not self.is_production

    def require_safe_for_production(self) -> None:
        """Stop the app from starting if the login bypass was left on in production."""
        if self.is_production and self.DEV_BYPASS_AUTH:
            raise RuntimeError(
                "DEV_BYPASS_AUTH must be false in production. "
                "Remove it from the environment or set it to false, then start the app again."
            )


settings = Settings()
