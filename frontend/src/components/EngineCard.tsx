import { Check, ChevronDown, Cpu, Lightbulb, RefreshCw, Terminal } from "lucide-preact";
import type { JSX } from "preact";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dropdown, DropdownFooter, DropdownItem, DropdownMenu } from "@/components/ui/dropdown";
import { NativeSelect } from "@/components/ui/select";
import type {
  AgentItem,
  AuthSource,
  SessionOptionChoice,
  SessionOptionControl,
  SessionOptionsPayload,
  TranslateFn,
} from "@/lib/types";
import { cn } from "@/lib/utils";

export function formatAuthSourceText(
  source: AuthSource | undefined,
  account: string | undefined,
  t: TranslateFn,
): string {
  const map: Record<string, string> = {
    magpie_connected: t("authSourceMagpieConnected", "Connected to Magpie gateway"),
    magpie_offline: t("authSourceMagpieOffline", "Magpie configured but not running"),
    local_cli: t("authSourceLocalCli", "Reusing local CLI login"),
    saved_key: t("authSourceSavedKey", "Saved API Key in add-on"),
    env_var: t("authSourceEnvVar", "System env var"),
    session: t("authSourceSession", "Active session verified"),
  };
  const base = (source && map[source]) || "";
  if (!base) return "";
  return account ? `${base} (${account})` : base;
}

function renderGroupedOptions(control: SessionOptionControl | null | undefined) {
  const choices = control?.options || [];
  const hasGroups = choices.some((c) => Boolean(c.group));
  if (!hasGroups) {
    return choices.map((c) => (
      <option key={c.value} value={c.value} title={c.description || undefined}>
        {c.name || c.value}
      </option>
    ));
  }

  const groupOrder: string[] = [];
  const byGroup = new Map<string, SessionOptionChoice[]>();
  for (const choice of choices) {
    const g = choice.group || "";
    if (!byGroup.has(g)) {
      byGroup.set(g, []);
      groupOrder.push(g);
    }
    byGroup.get(g)!.push(choice);
  }

  return groupOrder.map((groupName) => {
    const items = byGroup.get(groupName) || [];
    const options = items.map((c) => (
      <option key={c.value} value={c.value} title={c.description || undefined}>
        {c.name || c.value}
      </option>
    ));
    if (!groupName) return options;
    return (
      <optgroup key={groupName} label={groupName}>
        {options}
      </optgroup>
    );
  });
}

export interface EngineCardProps {
  agents: AgentItem[];
  activeAgentId: string;
  agentMenuOpen: boolean;
  sessionOptions: SessionOptionsPayload | null;
  t: TranslateFn;
  onSetAgentMenuOpen: (open: boolean) => void;
  onSelectAgent: (agentId: string) => void;
  onInstallAgent: (agentId: string) => void;
  onRefreshAgents: () => void;
  onToggleAuth: () => void;
  onSelectModel: (value: string) => void;
  onSelectThoughtLevel: (value: string) => void;
}

export function EngineCard({
  agents,
  activeAgentId,
  agentMenuOpen,
  sessionOptions,
  t,
  onSetAgentMenuOpen,
  onSelectAgent,
  onInstallAgent,
  onRefreshAgents,
  onToggleAuth,
  onSelectModel,
  onSelectThoughtLevel,
}: EngineCardProps) {
  const activeAvailable = agents.find((a) => a.id === activeAgentId && a.available);
  const activeAny = agents.find((a) => a.id === activeAgentId);
  const authSource = activeAny?.authSource || "none";
  const loggedIn = Boolean(activeAny?.loggedIn);
  const isMagpieConnected = authSource === "magpie_connected";
  const isMagpieOffline = authSource === "magpie_offline";

  const authBtnLabel = isMagpieConnected
    ? t("authMagpieConnectedBtn", "Magpie")
    : isMagpieOffline
      ? t("authMagpieOfflineBtn", "Magpie Offline")
      : loggedIn
        ? t("authLoggedInBtn", "Logged in")
        : t("authBtn", "Login");

  const authDetail = activeAny ? formatAuthSourceText(authSource, activeAny.authAccount, t) : "";
  const authBtnTitle =
    authDetail ||
    (loggedIn ? t("authStatusLoggedIn", "Logged in") : t("authStatusNotLoggedIn", "Not logged in"));

  const orderedAgents = [
    ...agents.filter((a) => a.available),
    ...agents.filter((a) => !a.available),
  ];

  const matchingOpts =
    sessionOptions && (!sessionOptions.agentId || sessionOptions.agentId === activeAgentId)
      ? sessionOptions
      : null;
  const hasModel = Boolean(matchingOpts?.model?.options && matchingOpts.model.options.length > 0);
  const hasThought = Boolean(
    matchingOpts?.thoughtLevel?.options && matchingOpts.thoughtLevel.options.length > 0,
  );
  const showOptionsBar = Boolean(matchingOpts && (hasModel || hasThought || matchingOpts.loading));
  const showLoading = Boolean(matchingOpts?.loading && !hasModel && !hasThought);

  return (
    <section
      class="flex flex-col gap-1.5 rounded-lg border border-border bg-card p-1.5"
      aria-label="Agent Runtime"
    >
      <div class="flex min-w-0 items-center gap-1.5">
        <Dropdown
          id="agent-picker"
          open={agentMenuOpen}
          onClose={() => onSetAgentMenuOpen(false)}
          class="min-w-0 flex-1"
        >
          <button
            id="agent-select-btn"
            type="button"
            aria-haspopup="listbox"
            aria-expanded={agentMenuOpen ? "true" : "false"}
            onClick={(e: MouseEvent) => {
              e.stopPropagation();
              onSetAgentMenuOpen(!agentMenuOpen);
            }}
            class="flex h-[26px] w-full min-w-0 cursor-pointer items-center gap-1.5 overflow-hidden rounded-md border border-transparent bg-muted px-2 text-left text-xs font-medium text-foreground transition-colors hover:border-border-strong"
          >
            <Terminal class="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
            <span id="agent-select-label" class="min-w-0 flex-1 truncate">
              {activeAvailable ? activeAvailable.name : t("noAvailableAgent", "No installed agent")}
            </span>
            <ChevronDown
              class={cn(
                "h-3 w-3 shrink-0 text-muted-foreground transition-transform duration-150",
                agentMenuOpen && "rotate-180",
              )}
              aria-hidden="true"
            />
          </button>

          <DropdownMenu id="agent-dropdown" open={agentMenuOpen}>
            {orderedAgents.map((agent) => {
              const isSelected = agent.available && agent.id === activeAgentId;
              return (
                <DropdownItem
                  key={agent.id}
                  selected={isSelected}
                  disabled={!agent.available}
                  data-agent-id={agent.id}
                  class={cn("agent-option", !agent.available && "unavailable")}
                  onClick={() => {
                    if (!agent.available) return;
                    onSelectAgent(agent.id);
                    onSetAgentMenuOpen(false);
                  }}
                >
                  <span class="agent-option-name min-w-0 flex-1 truncate">{agent.name}</span>

                  <div class="flex shrink-0 items-center gap-1.5">
                    {agent.available ? (
                      <>
                        {agent.authSource === "magpie_connected" ? (
                          <Badge
                            variant="success"
                            title={formatAuthSourceText(agent.authSource, agent.authAccount, t)}
                          >
                            Magpie
                          </Badge>
                        ) : agent.authSource === "magpie_offline" ? (
                          <Badge
                            variant="warning"
                            title={formatAuthSourceText(agent.authSource, agent.authAccount, t)}
                          >
                            Magpie
                          </Badge>
                        ) : agent.loggedIn ? (
                          <span
                            class="h-2 w-2 rounded-full bg-success"
                            title={
                              formatAuthSourceText(agent.authSource, agent.authAccount, t) ||
                              t("authStatusLoggedIn", "Logged in")
                            }
                          />
                        ) : null}
                        {isSelected ? <Check class="h-3.5 w-3.5 text-primary" /> : null}
                      </>
                    ) : agent.canInstall !== false ? (
                      <Button
                        size="xs"
                        variant="accentOutline"
                        class="agent-install-btn"
                        data-install-agent={agent.id}
                        disabled={Boolean(agent.installing)}
                        onClick={(e: MouseEvent) => {
                          e.stopPropagation();
                          if (!agent.installing) onInstallAgent(agent.id);
                        }}
                      >
                        {agent.installing
                          ? t("installingBtn", "Installing...")
                          : t("installBtn", "Install")}
                      </Button>
                    ) : null}
                  </div>
                </DropdownItem>
              );
            })}

            <DropdownFooter>
              <Button
                id="btn-refresh-agents"
                variant="ghost"
                size="sm"
                class="w-full justify-center text-[11.5px]"
                onClick={(e: MouseEvent) => {
                  e.stopPropagation();
                  onRefreshAgents();
                }}
              >
                <RefreshCw class="h-3 w-3" />
                <span>{t("refreshAgentsBtn", "Refresh list")}</span>
              </Button>
            </DropdownFooter>
          </DropdownMenu>
        </Dropdown>

        <button
          id="btn-auth"
          type="button"
          title={authBtnTitle}
          onClick={onToggleAuth}
          class={cn(
            "inline-flex h-[26px] shrink-0 cursor-pointer items-center gap-1.5 rounded-md border px-2 text-[11.5px] font-medium transition-colors whitespace-nowrap",
            loggedIn
              ? "is-logged-in border-success-border bg-success-soft text-success"
              : isMagpieOffline
                ? "is-magpie-offline border-warning-border bg-warning-soft text-warning"
                : "border-border bg-muted text-muted-foreground hover:border-border-strong hover:text-foreground",
          )}
        >
          <span
            aria-hidden="true"
            class={cn(
              "h-1.5 w-1.5 rounded-full",
              loggedIn
                ? "bg-success"
                : isMagpieOffline
                  ? "bg-warning"
                  : "bg-muted-foreground/60",
            )}
          />
          <span id="btn-auth-label">{authBtnLabel}</span>
        </button>
      </div>

      <div
        id="session-options-bar"
        hidden={!showOptionsBar}
        class="flex flex-wrap items-center gap-1.5 border-t border-border/70 pt-1.5"
      >
        <label
          id="model-select-wrap"
          hidden={!hasModel}
          class="flex min-w-0 flex-1 items-center gap-1 text-[11px] text-muted-foreground"
        >
          <Cpu class="h-3 w-3 shrink-0" aria-hidden="true" />
          <span class="shrink-0">{t("modelLabel", "Model")}</span>
          <NativeSelect
            id="model-select"
            aria-label="Model"
            class="h-6 min-w-0 flex-1 bg-muted px-1.5 text-[11.5px]"
            value={matchingOpts?.model?.currentValue || ""}
            disabled={Boolean(matchingOpts?.updating)}
            onChange={(e: JSX.TargetedEvent<HTMLSelectElement, Event>) => {
              if (e.currentTarget.value) onSelectModel(e.currentTarget.value);
            }}
          >
            {renderGroupedOptions(matchingOpts?.model)}
          </NativeSelect>
        </label>

        <label
          id="thought-select-wrap"
          hidden={!hasThought}
          class="flex min-w-0 items-center gap-1 text-[11px] text-muted-foreground"
        >
          <Lightbulb class="h-3 w-3 shrink-0" aria-hidden="true" />
          <span class="shrink-0">{t("thoughtLevelLabel", "Thinking")}</span>
          <NativeSelect
            id="thought-select"
            aria-label="Thinking"
            class="h-6 w-auto min-w-[78px] bg-muted px-1.5 text-[11.5px]"
            value={matchingOpts?.thoughtLevel?.currentValue || ""}
            disabled={Boolean(matchingOpts?.updating)}
            onChange={(e: JSX.TargetedEvent<HTMLSelectElement, Event>) => {
              if (e.currentTarget.value) onSelectThoughtLevel(e.currentTarget.value);
            }}
          >
            {renderGroupedOptions(matchingOpts?.thoughtLevel)}
          </NativeSelect>
        </label>

        <span
          id="session-options-status"
          hidden={!showLoading}
          class="text-[11px] text-muted-foreground"
        >
          {t("loadingSessionOptions", "Loading models...")}
        </span>
      </div>
    </section>
  );
}
