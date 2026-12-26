import type { JSX } from "preact";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatAuthSourceText } from "@/components/EngineCard";
import type { AuthStatePayload, TranslateFn } from "@/lib/types";
import { cn } from "@/lib/utils";

export interface AuthPanelProps {
  authState: AuthStatePayload | null;
  envVar: string;
  apiKey: string;
  t: TranslateFn;
  onEnvVarChange: (value: string) => void;
  onApiKeyChange: (value: string) => void;
  onRefresh: () => void;
  onClose: () => void;
  onAuthenticateMethod: (agentId: string | undefined, methodId: string) => void;
  onSaveKey: () => void;
  onClearKey: () => void;
  onRetry: () => void;
}

export function AuthPanel({
  authState,
  envVar,
  apiKey,
  t,
  onEnvVarChange,
  onApiKeyChange,
  onRefresh,
  onClose,
  onAuthenticateMethod,
  onSaveKey,
  onClearKey,
  onRetry,
}: AuthPanelProps) {
  const isOpen = Boolean(authState);
  const loggedIn = Boolean(authState?.loggedIn);
  const source = authState?.authSource || "none";
  const sourceText = authState ? formatAuthSourceText(source, authState.authAccount, t) : "";

  const statusText = !authState
    ? ""
    : source === "magpie_connected" || source === "magpie_offline"
      ? sourceText
      : loggedIn
        ? `${t("authStatusLoggedIn", "Logged in")}${sourceText ? ` · ${sourceText}` : ""}`
        : t("authStatusNotLoggedIn", "Not logged in");

  const reasonText =
    authState?.required
      ? (() => {
          const base = t("authRequiredNotice", "{name} requires authentication.").replace(
            "{name}",
            authState.agentName || authState.agentId || "",
          );
          return authState.reason ? `${base} (${authState.reason})` : base;
        })()
      : "";

  const methods = (authState?.methods || []).filter((m) => m.authType !== "env_var");

  return (
    <section
      id="auth-panel"
      hidden={!isOpen}
      class="flex flex-col gap-2 rounded-lg border border-border bg-card p-2.5 shadow-sm"
    >
      <div class="flex items-start justify-between gap-2">
        <div class="flex min-w-0 flex-wrap items-center gap-1.5">
          <span id="auth-title" class="text-xs font-semibold text-foreground">
            {authState
              ? `${t("authTitle", "Sign in to Agent")} · ${authState.agentName || authState.agentId || ""}`
              : t("authTitle", "Sign in to Agent")}
          </span>
          <Badge id="auth-key-badge" variant="default" hidden={!authState?.hasSavedKey}>
            {t("authSavedKeyBadge", "API Key configured")}
          </Badge>
        </div>
        <div class="flex shrink-0 items-center gap-1">
          <Button id="btn-auth-refresh" size="xs" variant="secondary" onClick={onRefresh}>
            {t("authRefreshBtn", "Refresh")}
          </Button>
          <Button id="btn-auth-close" size="xs" variant="ghost" onClick={onClose}>
            {t("authCloseBtn", "Close")}
          </Button>
        </div>
      </div>

      <div
        id="auth-status-banner"
        hidden={!isOpen}
        class={cn(
          "rounded-md border px-2 py-1.5 text-[11.5px] font-medium",
          loggedIn
            ? "border-success-border bg-success-soft text-success"
            : "border-warning-border bg-warning-soft text-warning",
        )}
      >
        {statusText}
      </div>

      <div
        id="auth-reason"
        hidden={!authState?.required}
        class="rounded-md border border-destructive-border bg-destructive-soft px-2 py-1.5 text-[11.5px] text-destructive"
      >
        {reasonText}
      </div>

      <div id="auth-methods-list" class="flex flex-col gap-1.5">
        {methods.map((method) => {
          const isBusy = authState?.authenticatingMethodId === method.id;
          return (
            <div
              key={method.id}
              class="flex items-center justify-between gap-2 rounded-md border border-border bg-muted/60 px-2 py-1.5"
            >
              <div class="min-w-0 flex-1">
                <div class="truncate text-xs font-medium text-foreground">
                  {method.name || method.id}
                </div>
                {method.description ? (
                  <div class="text-[11px] text-muted-foreground">{method.description}</div>
                ) : null}
              </div>
              <Button
                size="sm"
                variant="accentOutline"
                data-auth-method={method.id}
                disabled={isBusy}
                onClick={() => onAuthenticateMethod(authState?.agentId, method.id)}
              >
                {isBusy ? t("authSigningInBtn", "Signing in...") : t("authSignInBtn", "Sign in")}
              </Button>
            </div>
          );
        })}
      </div>

      <div class="flex flex-col gap-1.5 border-t border-border pt-2">
        <label class="text-[11px] font-medium text-muted-foreground">
          {t("authApiKeyLabel", "Or use API Key")}
        </label>
        <div class="grid grid-cols-2 gap-1.5">
          <Input
            id="auth-env-var"
            type="text"
            value={envVar}
            placeholder={t("authApiKeyEnvPlaceholder", "Env var (e.g. ANTHROPIC_API_KEY)")}
            onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
              onEnvVarChange(e.currentTarget.value)
            }
          />
          <Input
            id="auth-api-key"
            type="password"
            autocomplete="off"
            value={apiKey}
            placeholder={t("authApiKeyValPlaceholder", "Paste API Key")}
            onInput={(e: JSX.TargetedEvent<HTMLInputElement, Event>) =>
              onApiKeyChange(e.currentTarget.value)
            }
          />
        </div>
        <div class="flex flex-wrap items-center justify-end gap-1.5">
          <Button
            id="btn-auth-clear-key"
            size="sm"
            variant="destructive"
            hidden={!authState?.hasSavedKey}
            onClick={onClearKey}
          >
            {t("authClearKeyBtn", "Clear Key")}
          </Button>
          <Button
            id="btn-auth-retry"
            size="sm"
            variant="secondary"
            hidden={!(authState?.required || authState?.hasPendingPrompt)}
            onClick={onRetry}
          >
            {t("authRetryBtn", "I've Logged In — Retry")}
          </Button>
          <Button id="btn-auth-save-key" size="sm" variant="default" onClick={onSaveKey}>
            {t("authSaveKeyBtn", "Save Key")}
          </Button>
        </div>
      </div>
    </section>
  );
}
