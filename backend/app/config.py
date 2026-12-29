from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# One .env at the repo root serves every way of running the API; a backend/.env (or the
# working directory's .env) overrides it. Real environment variables beat both.
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(_ROOT_ENV, ".env"), extra="ignore")

    env: str = "development"
    app_name: str = "Notestack"
    frontend_url: str = "http://localhost:5173"
    api_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173"

    # Local default is a SQLite file (relative to the working directory, normally backend/).
    # Prod and docker-compose use Postgres: postgresql+psycopg://user:pass@host:5432/db
    # (plain postgres:// and postgresql:// URLs are rewritten to use psycopg, see below)
    database_url: str = "sqlite:///./notestack.db"

    # Worker (Postgres backed queue, see app/worker.py)
    worker_concurrency: int = 4
    worker_poll_seconds: float = 1.0
    # Idle: with no jobs and no API requests for this long the worker stops querying so Neon can suspend (it does
    # after 5 minutes without queries). 0 = always poll. See app/services/wake.py.
    worker_idle_after_seconds: float = 120
    # While idle it still wakes for anything due (scheduled posts, delayed jobs, videos, email batches), and at
    # least this often.
    worker_idle_max_seconds: float = 6 * 3600
    # The file the API touches to wake a worker in another container: on a volume both mount. Empty =
    # /data/worker-wake when /data exists (the Droplet's appdata volume), else .worker-wake.
    worker_wake_file: str = ""
    job_stale_seconds: int = 900  # a running job with no heartbeat for this long is retried
    # Run the worker loop inside the API process (local dev: one command, no second terminal).
    # None = on in development, off elsewhere.
    run_worker_in_api: bool | None = None

    # Auth
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 72
    jwt_refresh_expiration_days: int = 30
    # Guests: the iOS app without an account (services/guests.py). The allowance is once per device; raising the epoch
    # (1 to 3) gives every device one fresh allowance, so it can be raised twice, ever. Caps are new guests a day, in all
    # and from devices Apple could not vouch for.
    guest_mode_enabled: bool = True
    guest_epoch: int = Field(1, ge=1, le=3)
    guest_daily_cap: int = 100000
    guest_daily_cap_unverified: int = 1000
    # Apple DeviceCheck: a key (.p8) with DeviceCheck turned on, of the team in APPLE_TEAM_ID. Builds run from Xcode use
    # Apple's development server; TestFlight and the App Store use production.
    devicecheck_key_id: str = ""
    devicecheck_private_key: str = ""
    devicecheck_development: bool = False
    google_client_id: str = ""
    # Setting the secret switches Google sign in from the GIS popup to the redirect flow
    # (server side code exchange). The redirect URI must be listed on the OAuth client.
    google_client_secret: str = ""
    google_redirect_uri: str = ""  # defaults to {api_url}/api/auth/google/callback
    # The mobile apps' own Google OAuth clients (comma separated). Their native sign in usually mints tokens for the web
    # client above; these are accepted too, in case a token names the app's own client.
    google_ios_client_ids: str = ""
    google_android_client_ids: str = ""

    # Sign in with Apple. The iOS app signs in natively (its bundle ids are the token audience); the web uses the
    # Services ID and the redirect flow. The .p8 key signs the client secret for the code exchange and revocation.
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""  # the .p8 file's contents (newlines may be written as \n)
    apple_bundle_ids: str = ""  # e.g. ai.notestack.app
    apple_services_id: str = ""  # e.g. ai.notestack.web
    apple_redirect_uri: str = ""  # defaults to {api_url}/api/auth/apple/callback

    # Email (Resend)
    email_provider: str = "console"  # resend | console
    resend_api_key: str = ""
    from_email: str = "Notestack <hello@notestack.ai>"
    alerts_email: str = "arslan@firebird-technologies.com"
    unsubscribe_secret: str = "change-me-too"
    update_email_send_hour: int = 9

    # Storage: auto = local disk when no R2 account or endpoint is set, else R2 (S3 compatible)
    storage_backend: str = "auto"  # auto | r2 | local
    local_storage_dir: str = ".storage"
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = "notestack-assets"
    r2_endpoint_url: str = ""  # override for MinIO locally; defaults to the R2 account endpoint
    r2_public_base_url: str = ""  # optional custom domain for public objects
    # Folder inside the bucket, so Notestack can share a bucket with other apps. Empty = bucket root.
    r2_prefix: str = ""
    r2_presign_ttl_seconds: int = 3600
    max_upload_bytes: int = 300 * 1024 * 1024
    # A file imported as a post (Markdown, text, VTT, HTML, PDF): larger ones are refused before indexing.
    max_source_file_bytes: int = 10 * 1024 * 1024

    # Posts an infographic reads, and a report that is not built from themes (REPORT_PLANNER below). A quiz or flashcard set reads up to that many straight from the posts; with more (no limit
    # on how many are picked) it reads a small sample of the ideas already extracted from them, so its size does not grow.
    artifact_max_posts: int = 20
    # Characters of post text a report, quiz or flashcard set may read in all (split evenly between the posts, 1,500 at least each).
    artifact_passage_budget: int = 120_000
    # The same for a quiz: it needs less text than a report to ask good questions.
    artifact_quiz_passage_budget: int = 30_000
    # Ideas (already extracted from each post) in the evidence of a flashcard set, or of a quiz above ARTIFACT_MAX_POSTS posts.
    artifact_idea_sample: int = 30

    # Reports. "themes": the posts' stored ideas are grouped into weighted themes, a blueprint plans the report, and each section is
    # written from its own evidence (pipeline/report_themes.py). "legacy": the posts' text goes straight to the writer, at most
    # ARTIFACT_MAX_POSTS of them. Chats, small selections and posts without stored ideas always use the legacy way.
    report_planner: str = "themes"
    # Posts a themed report reads: 0 = every post picked (the plan's indexed_posts still applies).
    report_max_posts: int = 0
    # Posts whose ideas are extracted while the report is made (in parallel); the rest are represented by their opening.
    report_inline_ideas: int = 25

    # LLM (LiteLLM model strings; Z.ai GLM by default)
    llm_model: str = "openai/glm-5.3"
    llm_fast_model: str = "openai/glm-5.3-flash"
    llm_report_model: str = ""  # optional: writes report prose (default: the fast model, with a bigger output cap)
    # Chat triage (small talk, off topic, follow up rewriting). Empty = LLM_FAST_MODEL.
    llm_triage_model: str = ""
    # TypeSafe Jev classifier for chat triage. When set, triage uses Jev instead of an LLM call.
    typesafe_api_key: str = ""
    typesafe_model: str = "jev-latest"
    typesafe_url: str = "https://api.typesafe.ai"
    # Firecrawl: crawls sites without an RSS feed and renders JavaScript pages. Empty = plain HTTP only.
    firecrawl_api_key: str = ""
    firecrawl_url: str = "https://api.firecrawl.dev"
    # Help bot (bottom right widget). Empty = LLM_FAST_MODEL.
    support_llm_model: str = ""
    support_enabled: bool = True
    support_messages_per_minute: int = 20
    llm_api_base: str = "https://api.z.ai/api/paas/v4"
    llm_api_key: str = ""
    llm_temperature: float = 1.0  # Z.ai recommends 1.0 for GLM-5.x
    # Reasoning output counts against max_tokens, so leave headroom for the structured answer.
    llm_max_tokens: int = 10000
    # The output cap of the fast model: quizzes, flashcards, infographics, idea extraction, template suggestions. A cap, not a target:
    # only the tokens written are charged, and the thinking counts too, so keep room for it. Measured answers are under 3,000.
    llm_fast_max_tokens: int = 6000
    llm_max_concurrent: int = 6  # model calls in flight at once across all jobs: quizzes and flashcards run two at a time per job
    # GLM-5.x always reasons (it cannot be disabled); this sets how hard. low | high | max
    llm_reasoning_effort: str = "low"
    # Seconds before a model request is given up (LiteLLM's own default is 600). Chat calls use the shorter ones.
    llm_timeout_seconds: float = 300.0
    chat_llm_timeout_seconds: float = 90.0  # research agent and answer writer
    chat_fast_timeout_seconds: float = 25.0  # triage, query expansion

    # Corpus: posts as markdown files. R2 is the source of truth; each process keeps a disk cache.
    corpus_cache_dir: str = ".corpus-cache"
    research_max_steps: int = 10
    # Chat speed. CHAT_STREAM_ANSWERS streams the answer token by token from our own writer call (app/pipeline/writer.py)
    # instead of dspy's one-shot answer step. CHAT_FAST_PATH answers quick questions from a keyword prefetch in one
    # call when the prefetch is strong. CHAT_PARALLEL_PARTS researches the parts of a multi-part question at once.
    chat_stream_answers: bool = True
    chat_fast_path: bool = True
    chat_parallel_parts: bool = True
    # Exact repeats of a first question in a notebook reuse the saved answer while the posts are unchanged. 0 = off.
    chat_answer_cache_days: int = 7
    # Empty = LLM_MODEL. The model that writes (and streams) chat answers once research is done.
    llm_writer_model: str = ""
    # Skip the R2 manifest check when this process synced the same corpus this recently. Writes reset it.
    corpus_sync_ttl_seconds: float = 30.0
    # After an answer, how long the chat stream waits for the memory update so it can say what was saved.
    memory_notice_wait_seconds: float = 25.0

    # Chat memory: topic files built from a notebook's chats (docs/CHAT_RECALL_IMPLEMENTATION.md).
    # CHAT_MEMORY_ENABLED writes the files after each answer. CHAT_MEMORY_READ lets answers use them.
    chat_memory_enabled: bool = True
    chat_memory_read: bool = False
    chat_memory_delay_seconds: float = 10.0
    chat_memory_max_rounds_per_job: int = 12
    chat_memory_summary_chars: int = 1400
    chat_memory_recent_rounds: int = 4
    chat_memory_context_chars: int = 3000
    chat_memory_topics_shown: int = 12
    # Log what the research agent is given on every chat message (conversation, writer notes, chat memory). The logs
    # then hold writers' text, so it is on only in development unless CHAT_CONTEXT_LOG=true. None follows ENV.
    chat_context_log: bool | None = None

    # Langfuse tracing for the notebook chat (app/observability/langfuse.py): one trace per message with every stage,
    # the outcome code, user ratings and judge scores. Empty keys = off. LANGFUSE_HOST: cloud or a self-hosted URL.
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""
    # Send only sizes, never writers' text (questions, answers, passages), unless this is false. Turn it off only
    # with a self-hosted Langfuse.
    langfuse_mask_text: bool = True
    # Share of archive answers scored by the LLM judge in the worker (relevance, faithfulness, false refusals).
    chat_judge_sample_rate: float = 0.2

    # PostHog product analytics (app/observability/posthog_client.py): every signed-in user's actions, keyed by their
    # user id, so the web app's sessions and the server's events land on one person. Empty key = off. Events carry ids,
    # kinds and counts only, never what a writer wrote.
    posthog_api_key: str = ""
    posthog_host: str = "https://us.i.posthog.com"

    # Retrieval (docs/plan: post cards + long context). CHAT_ROUTER replaces the keyword prefetch / fast path with
    # tiers: Tier A puts the whole notebook in the prompt when it fits CHAT_FULL_NOTEBOOK_TOKENS, Tier B picks posts
    # with card + passage BM25 up to CHAT_EVIDENCE_TOKENS, Tier C is the research agent when neither is answered.
    chat_router: bool = False
    chat_full_notebook_tokens: int = 60_000
    chat_evidence_tokens: int = 30_000
    chat_query_expansion: bool = True
    # Post cards: one fast-model call per post at ingest (summary, topics, names, synonyms, questions it answers).
    post_cards_enabled: bool = True

    # ElevenLabs (premade voices by default; a consented clone can replace host A)
    elevenlabs_api_key: str = ""
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_voice_a: str = "EXAVITQu4vr4xnSDxMaL"  # Sarah (premade)
    elevenlabs_voice_b: str = "JBFqnCBsd6RMkjVDRZzb"  # George (premade)

    # Social publishing (Launchpad). Redirect URIs:
    # {API_URL}/api/social/{x,facebook,instagram,threads,linkedin}/callback
    social_token_key: str = ""  # Fernet key; derived from JWT_SECRET when empty
    # Comma-separated Notestack account emails that can see/use X and Meta channels before approval. Empty denies
    # everyone; set to * only after the providers approve the public launch. The old META_ name remains an alias.
    social_review_allowed_emails: str = Field(
        "", validation_alias=AliasChoices("SOCIAL_REVIEW_ALLOWED_EMAILS", "META_SOCIAL_ALLOWED_EMAILS")
    )
    x_enabled: bool = False  # Opt in with X_ENABLED=true after configuring the X OAuth client.
    x_client_id: str = ""
    x_client_secret: str = ""
    # Facebook Pages connect through Facebook Login for Business. Its configuration should use a system-user token
    # and include pages_show_list, pages_read_engagement and pages_manage_posts.
    facebook_enabled: bool = False
    facebook_client_id: str = Field("", validation_alias=AliasChoices("FACEBOOK_CLIENT_ID", "META_APP_ID"))
    facebook_client_secret: str = Field("", validation_alias=AliasChoices("FACEBOOK_CLIENT_SECRET", "META_APP_SECRET"))
    facebook_config_id: str = ""
    facebook_graph_version: str = "v26.0"
    threads_enabled: bool = False
    threads_client_id: str = ""  # Threads app ID from the Threads use case, not the Meta app ID.
    threads_client_secret: str = ""
    # New Meta apps connect Instagram through Unified Login. These are the main Meta app credentials plus the
    # configuration id generated by Instagram API -> API setup with Unified login.
    instagram_enabled: bool = False
    instagram_client_id: str = Field("", validation_alias=AliasChoices("INSTAGRAM_CLIENT_ID", "META_APP_ID"))
    instagram_client_secret: str = Field("", validation_alias=AliasChoices("INSTAGRAM_CLIENT_SECRET", "META_APP_SECRET"))
    instagram_config_id: str = ""
    instagram_graph_version: str = "v26.0"
    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    # blog2video: makes the videos. We call its public API with our own account's key (b2v_live_...), so every
    # video is charged to that account. Backend only: the key must never reach the browser or the logs.
    b2v_api_base_url: str = Field("", validation_alias=AliasChoices("B2V_API_BASE_URL", "B2V_API_URL"))
    b2v_api_key: str = ""
    # blog2video's web app: serves the template poster images (<app>/template-posters/<id>.webp).
    b2v_app_url: str = "https://blog2video.app"
    b2v_timeout_seconds: float = 30  # creates, uploads and full-project reads; other calls also wait 30s (STATUS_TIMEOUT)
    b2v_capacity_alert_below: int = 20  # log an error when our blog2video account has fewer videos left

    # Renderer
    renderer_url: str = "http://localhost:3100"
    internal_token: str = "internal-change-me"

    # MCP server (/mcp, plus the OAuth endpoints at the API root). Off unless MCP_ENABLED. Writers sign in through the web
    # app (FRONTEND_URL/connect); API_URL must be the public https address the clients use, it is the OAuth issuer.
    mcp_enabled: bool = False
    mcp_signing_key: str = ""  # signs MCP access tokens; empty = derived from JWT_SECRET, so web tokens are never valid here
    mcp_access_ttl_seconds: int = 3600
    mcp_refresh_ttl_days: int = 30
    mcp_template_preview_base_url: str = ""  # where template preview pictures live: {base}/<template-id>.png. Empty = use the app's own pictures
    mcp_media_domains: str = ""  # extra https hosts a video may play from in the chat view, comma separated (e.g. a CDN)
    openai_apps_challenge: str = ""  # token OpenAI asks to be served at /.well-known/openai-apps-challenge to verify the domain

    # MCP client: lets the research agent call selected tools on remote MCP servers. Connections and credentials are
    # owned by one user inside one workspace; tool annotations are retained so write/destructive tools stay visible.
    outbound_mcp_enabled: bool = True
    outbound_mcp_allow_http: bool = False  # local development escape hatch; production should always use HTTPS
    outbound_mcp_allowed_hosts: str = ""  # optional comma-separated exact host allowlist
    outbound_mcp_connect_timeout_seconds: float = 15
    outbound_mcp_call_timeout_seconds: float = 30
    outbound_mcp_max_result_chars: int = 12_000
    # OAuth for remote MCP servers. Google Workspace uses the app's GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET; that
    # Web client must also list the outbound MCP callback and be enabled for an AI-powered agent in Google Cloud.
    outbound_mcp_oauth_enabled: bool = True
    outbound_mcp_oauth_callback_uri: str = ""  # defaults to {api_url}/api/outbound-mcp/oauth/callback
    outbound_mcp_client_metadata_url: str = ""  # optional RFC 7591/CIMD client-id URL for compatible servers
    # JSON list of pre-registered clients for servers without DCR/CIMD. Match exact issuer + resource, never hostname.
    # [{"issuer":"https://auth.example","resource":"https://mcp.example/mcp","client_id":"...",
    #   "client_secret":"...","default_scopes":["read"],"authorization_params":{"audience":"..."}}]
    outbound_mcp_oauth_clients_json: str = ""

    # Composio: managed per-user OAuth plus user-scoped Gmail/Outlook MCP sessions. The project API key must stay on
    # the backend. End users only receive a short-lived hosted authorization link.
    composio_api_key: str = ""
    composio_mcp_url: str = "https://connect.composio.dev/mcp"  # display/catalog URL; runtime session URLs are scoped

    # Billing (Stripe). With BILLING_ENABLED=false everyone gets Studio limits and checkout is off.
    billing_enabled: bool = False
    stripe_secret_key: str = Field(
        "", validation_alias=AliasChoices("STRIPE_SECRET_KEY", "STRIPE_API_KEY", "STRIPE_SECRET")
    )
    stripe_webhook_secret: str = Field(
        "",
        validation_alias=AliasChoices(
            "STRIPE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SIGNING_SECRET", "STRIPE_SIGNING_SECRET"
        ),
    )
    # Optional existing Price ids. Empty = Notestack finds or creates prices by lookup key
    # (notestack_<plan>_<cycle>) from the plan table in services/plans.py.
    stripe_price_starter_monthly: str = ""
    stripe_price_starter_annual: str = ""
    stripe_price_writer_monthly: str = ""
    stripe_price_writer_annual: str = ""
    stripe_price_studio_monthly: str = ""
    stripe_price_studio_annual: str = ""
    # Launch offer: a Stripe promotion code (the code customers would type, e.g. LAUNCH50). While it is set, active and
    # has redemptions left, the web shows paid plans at its percent off with "Limited slots", and new checkouts apply it.
    # Set the cap on the code itself in Stripe ("Limit to N redemptions"): Stripe then refuses the N+1th. Empty = off.
    launch_discount_code: str = ""
    # In-app purchases (App Store, Google Play) through RevenueCat: its secret REST key, and the Authorization header
    # value its webhook sends (set both in the RevenueCat dashboard).
    revenuecat_secret_key: str = ""
    revenuecat_webhook_auth: str = ""
    # Local testing only: accept purchases from RevenueCat's Test Store (no Apple or Google account needed). Never on
    # in production, where a Test Store purchase would be a free plan.
    revenuecat_allow_test_store: bool = False

    @field_validator("run_worker_in_api", mode="before")
    @classmethod
    def _blank_is_default(cls, value):
        """RUN_WORKER_IN_API= (blank, as in .env.example) means "decide from ENV", not a parse error."""
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("database_url", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value):
        """Accept plain postgres:// or postgresql:// URLs (as Neon, Heroku etc. hand out) and
        point them at psycopg 3, the only Postgres driver installed. Query params pass through."""
        if isinstance(value, str):
            value = value.strip()
            for prefix in ("postgres://", "postgresql://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @property
    def outbound_mcp_allowed_host_list(self) -> list[str]:
        return [host.strip().lower() for host in self.outbound_mcp_allowed_hosts.split(",") if host.strip()]

    @property
    def outbound_mcp_oauth_callback_url(self) -> str:
        return self.outbound_mcp_oauth_callback_uri or f"{self.api_url.rstrip('/')}/api/outbound-mcp/oauth/callback"

    @property
    def google_mcp_oauth_client_id(self) -> str:
        return self.google_client_id

    @property
    def google_mcp_oauth_client_secret(self) -> str:
        return self.google_client_secret

    @property
    def worker_in_api(self) -> bool:
        return self.env == "development" if self.run_worker_in_api is None else self.run_worker_in_api

    @property
    def use_local_storage(self) -> bool:
        if self.storage_backend != "auto":
            return self.storage_backend == "local"
        return not (self.r2_account_id or self.r2_endpoint_url)

    @property
    def r2_endpoint(self) -> str:
        if self.r2_endpoint_url:
            return self.r2_endpoint_url
        return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"

    @property
    def google_redirect_url(self) -> str:
        return self.google_redirect_uri or f"{self.api_url.rstrip('/')}/api/auth/google/callback"

    @property
    def google_audiences(self) -> list[str]:
        """Every Google OAuth client whose ID tokens sign people in: the web client and the apps' own."""
        ids = [self.google_client_id, *self.google_ios_client_ids.split(","), *self.google_android_client_ids.split(",")]
        return [i.strip() for i in ids if i.strip()]

    @property
    def apple_bundle_id_list(self) -> list[str]:
        return [i.strip() for i in self.apple_bundle_ids.split(",") if i.strip()]

    @property
    def apple_redirect_url(self) -> str:
        return self.apple_redirect_uri or f"{self.api_url.rstrip('/')}/api/auth/apple/callback"

    @property
    def devicecheck_configured(self) -> bool:
        return bool(self.apple_team_id and self.devicecheck_key_id and self.devicecheck_private_key)

    @property
    def apple_configured(self) -> bool:
        """The key is needed for both flows: the code exchange (and so revoking on account deletion) signs with it."""
        return bool(self.apple_team_id and self.apple_key_id and self.apple_private_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
