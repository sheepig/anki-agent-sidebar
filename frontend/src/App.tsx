import { useCallback, useEffect, useRef, useState } from "preact/hooks";
import { AuthPanel } from "@/components/AuthPanel";
import { Composer } from "@/components/Composer";
import { EngineCard } from "@/components/EngineCard";
import { MessageList } from "@/components/MessageList";
import { QuickActionsDock } from "@/components/QuickActionsDock";
import type { ModeEditorForm } from "@/components/SettingsModesPanel";
import type { ProjectSettingsForm } from "@/components/SettingsProjectPanel";
import type { PromptsSettingsForm } from "@/components/SettingsPromptsPanel";
import { type SettingsNotice, SettingsView } from "@/components/SettingsView";
import { TopHeader } from "@/components/TopHeader";
import { hasPycmd, sendToPython, subscribeEvents } from "@/lib/bridge";
import {
  applyAcpUpdateToMessages,
  applyTurnDoneToMessages,
  applyTurnErrorToMessages,
  createAssistantTurn,
  disablePendingPermissions,
  insertBeforeTurn,
  makeModeForm,
  nextItemId,
} from "@/lib/chatState";
import type {
  AgentItem,
  AuthStatePayload,
  CardContext,
  CardVariable,
  ChatItem,
  InjectedCardContextPayload,
  LanguageOption,
  NewCardProposalPayload,
  NotePatchProposalPayload,
  PermissionRequestPayload,
  QuickAction,
  SessionOptionsPayload,
  SettingsStatePayload,
  SettingsTab,
  SidderEvent,
  StudyMode,
} from "@/lib/types";

export function App() {
  const [i18n, setI18n] = useState<Record<string, string>>({});
  const [language, setLanguage] = useState("auto");
  const [languages, setLanguages] = useState<LanguageOption[]>([]);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [activeAgentId, setActiveAgentId] = useState("");
  const [agentMenuOpen, setAgentMenuOpen] = useState(false);
  const [modes, setModes] = useState<StudyMode[]>([]);
  const [activeModeId, setActiveModeId] = useState("tutor");
  const [sessionOptions, setSessionOptions] = useState<SessionOptionsPayload | null>(null);
  const [lastContext, setLastContext] = useState<CardContext | null>(null);
  const [noteTypeFields, setNoteTypeFields] = useState<Record<string, string[]>>({
    Basic: ["Front", "Back"],
  });
  const [activeNoteType, setActiveNoteType] = useState("Basic");
  const [cardVariables, setCardVariables] = useState<CardVariable[]>([]);
  const [hasActiveCard, setHasActiveCard] = useState(false);

  const [messages, setMessages] = useState<ChatItem[]>([]);
  const [promptInput, setPromptInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);

  const [authState, setAuthState] = useState<AuthStatePayload | null>(null);
  const [authEnvVar, setAuthEnvVar] = useState("");
  const [authApiKey, setAuthApiKey] = useState("");

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<SettingsTab>("project");
  const [settingsNotice, setSettingsNotice] = useState<SettingsNotice | null>(null);

  const [projectForm, setProjectForm] = useState<ProjectSettingsForm>({
    decks: [],
    deckName: "",
    explicitProjectDir: "",
    resolvedProjectDir: "",
    autoAllowAllTools: true,
    requireConfirmNoteWrite: true,
    rolloverEnabled: true,
    cardContextInjectionEnabled: false,
    cardContextInjectionFields: [],
    mcpTools: [],
  });

  const [promptsForm, setPromptsForm] = useState<PromptsSettingsForm>({
    globalAgentsMdPath: "",
    resolvedGlobalAgentsMdPath: "",
    globalAgentsMd: "",
    projectAgentsMdPath: "",
    projectAgentsMd: "",
  });

  const [modeForm, setModeForm] = useState<ModeEditorForm>({
    editingModeId: "",
    creatingNewMode: false,
    name: "",
    outputFormat: "markdown",
    quickActions: [],
    activeQuickActionIndex: 0,
    dirty: false,
  });

  const promptInputRef = useRef<HTMLTextAreaElement>(null);
  const bootstrappedRef = useRef(false);
  const activeUserMsgIdRef = useRef<string | null>(null);
  const activeAssistantTurnIdRef = useRef<string | null>(null);
  const pendingModeReloadRef = useRef(false);
  const noticeTimerRef = useRef<number | null>(null);
  const i18nRef = useRef<Record<string, string>>({});
  const settingsOpenRef = useRef(false);
  const activeModeIdRef = useRef(activeModeId);

  i18nRef.current = i18n;
  settingsOpenRef.current = settingsOpen;
  activeModeIdRef.current = activeModeId;

  const t = useCallback((key: string, fallback = ""): string => {
    const dict = i18nRef.current;
    return (dict && dict[key]) || fallback || key;
  }, []);

  const showNotice = useCallback((message: string, isError = false) => {
    setSettingsNotice({ message, isError });
    if (noticeTimerRef.current !== null) {
      window.clearTimeout(noticeTimerRef.current);
    }
    noticeTimerRef.current = window.setTimeout(() => {
      setSettingsNotice(null);
      noticeTimerRef.current = null;
    }, 2600);
  }, []);

  const openSettings = useCallback(
    (open: boolean, preferredModeId?: string) => {
      setSettingsOpen(open);
      if (open) {
        sendToPython({ action: "open_settings" });
        setModeForm((prev) => {
          if (prev.creatingNewMode) return prev;
          const targetId = preferredModeId || prev.editingModeId || activeModeIdRef.current;
          const chosen =
            modes.find((m) => m.id === targetId) ||
            modes.find((m) => m.id === activeModeIdRef.current) ||
            modes[0];
          return chosen ? makeModeForm(chosen, prev, false) : prev;
        });
      }
    },
    [modes],
  );

  const dispatchPrompt = useCallback(
    (
      text: string,
      opts: {
        isTemplate?: boolean;
        displayText?: string;
        modeId?: string;
        quickActionIndex?: number;
      } = {},
    ) => {
      const cleaned = String(text || "").trim();
      if (!cleaned) return;
      if (settingsOpenRef.current) setSettingsOpen(false);

      const displayText = String(opts.displayText || "").trim() || cleaned;
      const userId = nextItemId("user");
      const assistantId = nextItemId("asst");
      activeUserMsgIdRef.current = userId;
      activeAssistantTurnIdRef.current = assistantId;

      setMessages((prev) => [
        ...prev,
        { id: userId, kind: "user", text: displayText },
        createAssistantTurn(assistantId, t("thinkingStatus", "Thinking...")),
      ]);
      setIsStreaming(true);

      const cmd: {
        action: "send_prompt";
        text: string;
        isTemplate: boolean;
        modeId?: string;
        quickActionIndex?: number;
      } = {
        action: "send_prompt",
        text: cleaned,
        isTemplate: Boolean(opts.isTemplate),
      };
      if (opts.modeId) cmd.modeId = opts.modeId;
      if (Number.isInteger(opts.quickActionIndex)) cmd.quickActionIndex = opts.quickActionIndex;
      sendToPython(cmd);
    },
    [t],
  );

  useEffect(() => {
    const handleEvent = (event: SidderEvent) => {
      const payload = (event.payload || {}) as Record<string, unknown>;

      if (event.type === "bootstrap") {
        bootstrappedRef.current = true;
        const nextI18n = (payload.i18n as Record<string, string>) || {};
        const nextModes = Array.isArray(payload.modes) ? (payload.modes as StudyMode[]) : [];
        const nextActiveModeId = (payload.activeModeId as string) || activeModeIdRef.current;

        i18nRef.current = nextI18n;
        setI18n(nextI18n);
        const resolvedLang = typeof payload.resolvedLanguage === "string" ? payload.resolvedLanguage : "en";
        document.documentElement.lang = resolvedLang;
        document.documentElement.dir = payload.isRtl ? "rtl" : "ltr";
        setLanguage((payload.language as string) || "auto");
        setLanguages(Array.isArray(payload.languages) ? (payload.languages as LanguageOption[]) : []);
        setAgents(Array.isArray(payload.agents) ? (payload.agents as AgentItem[]) : []);
        setActiveAgentId((payload.activeAgentId as string) || "");
        if (payload.sessionOptions && typeof payload.sessionOptions === "object") {
          setSessionOptions(payload.sessionOptions as SessionOptionsPayload);
        }
        setModes(nextModes);
        setActiveModeId(nextActiveModeId);

        if (payload.noteTypeFields && typeof payload.noteTypeFields === "object") {
          setNoteTypeFields(payload.noteTypeFields as Record<string, string[]>);
        }
        if (typeof payload.activeNoteType === "string" && payload.activeNoteType) {
          setActiveNoteType(payload.activeNoteType);
        }
        if (Array.isArray(payload.cardVariables)) {
          setCardVariables(payload.cardVariables as CardVariable[]);
          setHasActiveCard(Boolean(payload.hasActiveCard));
        }

        if (settingsOpenRef.current) {
          const shouldReloadForm = pendingModeReloadRef.current;
          if (shouldReloadForm) pendingModeReloadRef.current = false;
          setModeForm((prev) => {
            if (!shouldReloadForm && (prev.creatingNewMode || prev.dirty)) return prev;
            const preferredId = prev.editingModeId || nextActiveModeId;
            const chosen =
              nextModes.find((m) => m.id === preferredId) ||
              nextModes.find((m) => m.id === nextActiveModeId) ||
              nextModes[0];
            return chosen ? makeModeForm(chosen, prev, shouldReloadForm) : prev;
          });
        }
        return;
      }

      if (event.type === "settings_state") {
        const s = payload as SettingsStatePayload;
        if (s.language) setLanguage(s.language);
        if (Array.isArray(s.languages)) setLanguages(s.languages);
        if (Array.isArray(s.cardVariables)) {
          setCardVariables(s.cardVariables);
          setHasActiveCard(Boolean(s.hasActiveCard));
        }
        if (s.noteTypeFields && typeof s.noteTypeFields === "object") {
          setNoteTypeFields(s.noteTypeFields);
        }
        if (s.activeNoteType) setActiveNoteType(s.activeNoteType);

        setProjectForm((prev) => ({
          decks: Array.isArray(s.decks) ? s.decks : prev.decks,
          deckName: s.deckName ?? "",
          explicitProjectDir: s.explicitProjectDir ?? "",
          resolvedProjectDir: s.resolvedProjectDir ?? "",
          autoAllowAllTools:
            typeof s.autoAllowAllTools === "boolean"
              ? s.autoAllowAllTools
              : prev.autoAllowAllTools,
          requireConfirmNoteWrite:
            typeof s.requireConfirmNoteWrite === "boolean"
              ? s.requireConfirmNoteWrite
              : prev.requireConfirmNoteWrite,
          rolloverEnabled:
            typeof s.rolloverEnabled === "boolean" ? s.rolloverEnabled : prev.rolloverEnabled,
          cardContextInjectionEnabled:
            typeof s.cardContextInjectionEnabled === "boolean"
              ? s.cardContextInjectionEnabled
              : prev.cardContextInjectionEnabled,
          cardContextInjectionFields: Array.isArray(s.cardContextInjectionFields)
            ? s.cardContextInjectionFields
            : prev.cardContextInjectionFields,
          mcpTools: Array.isArray(s.mcpTools) ? s.mcpTools : prev.mcpTools,
        }));
        setPromptsForm({
          globalAgentsMdPath: s.globalAgentsMdPath ?? "",
          resolvedGlobalAgentsMdPath: s.resolvedGlobalAgentsMdPath ?? "",
          globalAgentsMd: s.globalAgentsMd ?? "",
          projectAgentsMdPath: s.projectAgentsMdPath ?? "",
          projectAgentsMd: s.projectAgentsMd ?? "",
        });
        return;
      }

      if (event.type === "picked_project_dir") {
        if (typeof payload.path === "string" && payload.path) {
          setProjectForm((prev) => ({ ...prev, explicitProjectDir: payload.path as string }));
        }
        return;
      }

      if (event.type === "settings_notice") {
        showNotice(
          (payload.message as string) || t("savedNotice", "Saved."),
          Boolean(payload.isError),
        );
        return;
      }

      if (event.type === "card_context") {
        const ctx = payload as CardContext;
        if (ctx.noteTypeFields && typeof ctx.noteTypeFields === "object") {
          setNoteTypeFields(ctx.noteTypeFields);
        }
        if (ctx.activeNoteType) setActiveNoteType(ctx.activeNoteType);
        if (Array.isArray(ctx.cardVariables)) {
          setCardVariables(ctx.cardVariables);
          setHasActiveCard(Boolean(ctx.hasActiveCard));
        }
        setLastContext(ctx);
        return;
      }

      if (event.type === "session_rolled_over") {
        setMessages((prev) => [
          ...prev,
          {
            id: nextItemId("sys"),
            kind: "system",
            text: t("sessionRolledOver", "Context near model limit — started a fresh session."),
          },
        ]);
        return;
      }

      if (event.type === "system_message") {
        if (typeof payload.message === "string" && payload.message) {
          setMessages((prev) => [
            ...prev,
            { id: nextItemId("sys"), kind: "system", text: payload.message as string },
          ]);
        }
        return;
      }

      if (event.type === "auth_required" || event.type === "auth_state") {
        const auth = payload as AuthStatePayload;
        if (settingsOpenRef.current) setSettingsOpen(false);
        setAuthState(auth);
        setAuthEnvVar((prev) => (prev ? prev : auth.envVar || ""));
        return;
      }

      if (event.type === "auth_succeeded") {
        setAuthApiKey("");
        setAuthState(null);
        return;
      }

      if (event.type === "session_options") {
        setSessionOptions(payload as SessionOptionsPayload);
        return;
      }

      if (event.type === "turn_started") {
        const rawInjected = payload.injectedContext;
        const injectedContext =
          rawInjected &&
          typeof rawInjected === "object" &&
          Array.isArray((rawInjected as InjectedCardContextPayload).fields) &&
          (rawInjected as InjectedCardContextPayload).fields.length > 0
            ? (rawInjected as InjectedCardContextPayload)
            : undefined;
        if (typeof payload.userText === "string" && payload.userText) {
          const text = payload.userText;
          setMessages((prev) => {
            const targetId = activeUserMsgIdRef.current;
            if (targetId && prev.some((it) => it.id === targetId && it.kind === "user")) {
              return prev.map((it) =>
                it.id === targetId && it.kind === "user"
                  ? { ...it, text, ...(injectedContext ? { injectedContext } : {}) }
                  : it,
              );
            }
            const newId = nextItemId("user");
            activeUserMsgIdRef.current = newId;
            return [
              ...prev,
              { id: newId, kind: "user", text, ...(injectedContext ? { injectedContext } : {}) },
            ];
          });
        }
        return;
      }

      if (event.type === "permission_request") {
        const req = payload as unknown as PermissionRequestPayload;
        if (!req.requestId) return;
        const card: ChatItem = {
          id: nextItemId("perm"),
          kind: "permission",
          requestId: req.requestId,
          title: req.title || "",
          options: Array.isArray(req.options) ? req.options : [],
          pending: true,
          resultText: "",
        };
        setMessages((prev) => insertBeforeTurn(prev, activeAssistantTurnIdRef.current, card));
        return;
      }

      if (event.type === "note_patch_proposal") {
        const p = payload as unknown as NotePatchProposalPayload;
        if (!p.proposalId) return;
        const card: ChatItem = {
          id: nextItemId("patch"),
          kind: "note_patch_proposal",
          proposalId: p.proposalId,
          noteId: String(p.noteId ?? ""),
          reason: p.reason || "",
          fieldPatches: Array.isArray(p.fieldPatches) ? p.fieldPatches : [],
          addTags: Array.isArray(p.addTags) ? p.addTags : [],
          status: p.status || "pending",
          errorText: "",
          submitting: false,
        };
        const targetBefore = p.placement === "after" ? null : activeAssistantTurnIdRef.current;
        setMessages((prev) => insertBeforeTurn(prev, targetBefore, card));
        return;
      }

      if (event.type === "new_card_proposal") {
        const p = payload as unknown as NewCardProposalPayload;
        if (!p.proposalId) return;
        const rawFields = p.fields && typeof p.fields === "object" ? p.fields : {};
        const fields: Record<string, string> = {};
        for (const [k, v] of Object.entries(rawFields)) {
          fields[k] = String(v ?? "");
        }
        const card: ChatItem = {
          id: nextItemId("newcard"),
          kind: "new_card_proposal",
          proposalId: p.proposalId,
          deckName: p.deckName || "",
          noteType: p.noteType || "",
          reason: p.reason || "",
          fields,
          status: p.status || "pending",
          errorText: "",
          submitting: false,
        };
        setMessages((prev) => insertBeforeTurn(prev, activeAssistantTurnIdRef.current, card));
        return;
      }

      if (event.type === "proposal_status") {
        const proposalId = payload.proposalId as string;
        if (!proposalId) return;
        const status = (payload.status as string) || "";
        const errorText = (payload.error as string) || "";
        setMessages((prev) =>
          prev.map((it) =>
            (it.kind === "note_patch_proposal" || it.kind === "new_card_proposal") &&
            it.proposalId === proposalId
              ? { ...it, status, errorText, submitting: false }
              : it,
          ),
        );
        return;
      }

      if (event.type === "acp_update") {
        const kind = payload.updateType as string;
        const chunkText = (payload.text as string) || "";
        if (
          ((kind === "agent_message_chunk" || kind === "agent_message") && chunkText) ||
          (kind === "agent_thought_chunk" && chunkText) ||
          kind === "tool_call" ||
          kind === "tool_call_update"
        ) {
          setMessages((prev) => {
            const res = applyAcpUpdateToMessages(prev, activeAssistantTurnIdRef.current, payload, t);
            activeAssistantTurnIdRef.current = res.turnId;
            return res.items;
          });
        }
        return;
      }

      if (event.type === "turn_done") {
        const turnId = activeAssistantTurnIdRef.current;
        activeAssistantTurnIdRef.current = null;
        activeUserMsgIdRef.current = null;
        setIsStreaming(false);
        setMessages((prev) => applyTurnDoneToMessages(prev, turnId, payload, t));
        return;
      }

      if (event.type === "error") {
        const turnId = activeAssistantTurnIdRef.current;
        activeAssistantTurnIdRef.current = null;
        activeUserMsgIdRef.current = null;
        setIsStreaming(false);
        const errMsg = (payload.message as string) || t("unknownError", "Unknown error");
        setMessages((prev) => applyTurnErrorToMessages(prev, turnId, errMsg, t));
      }
    };

    const unsubscribe = subscribeEvents(handleEvent);

    let timerId: number | null = null;
    const requestBootstrap = (attempt: number) => {
      if (bootstrappedRef.current || attempt > 20) return;
      if (hasPycmd()) sendToPython({ action: "ready" });
      timerId = window.setTimeout(() => requestBootstrap(attempt + 1), 150);
    };
    requestBootstrap(0);

    return () => {
      unsubscribe();
      if (timerId !== null) window.clearTimeout(timerId);
    };
  }, [showNotice, t]);

  const activeModeObj = modes.find((m) => m.id === activeModeId) || null;

  const markProposalSubmitting = useCallback((proposalId: string) => {
    setMessages((prev) =>
      prev.map((it) =>
        (it.kind === "note_patch_proposal" || it.kind === "new_card_proposal") &&
        it.proposalId === proposalId
          ? { ...it, submitting: true }
          : it,
      ),
    );
  }, []);

  const handleRespondPermission = useCallback(
    (requestId: string, optionId: string, label: string, cancelled: boolean) => {
      const resultText = cancelled
        ? t("permissionCancelledNote", "Cancelled")
        : t("permissionSelectedNote", "Selected: {choice}").replace(
            "{choice}",
            label || optionId,
          );
      setMessages((prev) =>
        prev.map((it) =>
          it.kind === "permission" && it.requestId === requestId && it.pending
            ? { ...it, pending: false, resultText }
            : it,
        ),
      );
      sendToPython({ action: "respond_permission", requestId, optionId, cancelled });
    },
    [t],
  );

  const handleApplyNotePatch = useCallback(
    (proposalId: string) => {
      markProposalSubmitting(proposalId);
      sendToPython({ action: "apply_note_patch", proposalId });
    },
    [markProposalSubmitting],
  );

  const handleDismissNotePatch = useCallback(
    (proposalId: string) => {
      markProposalSubmitting(proposalId);
      sendToPython({ action: "dismiss_note_patch", proposalId });
    },
    [markProposalSubmitting],
  );

  const handleApplyNewCard = useCallback(
    (proposalId: string) => {
      markProposalSubmitting(proposalId);
      sendToPython({ action: "apply_new_card", proposalId });
    },
    [markProposalSubmitting],
  );

  const handleDismissNewCard = useCallback(
    (proposalId: string) => {
      markProposalSubmitting(proposalId);
      sendToPython({ action: "dismiss_new_card", proposalId });
    },
    [markProposalSubmitting],
  );

  const handleSaveMode = () => {
    const modeName = modeForm.name.trim();
    if (!modeName) {
      showNotice(t("modeNameRequired", "Display Name is required."), true);
      return;
    }
    const modeId = modeForm.creatingNewMode ? "" : modeForm.editingModeId;
    const outputFormat = modeForm.outputFormat || "markdown";
    const quickActions: QuickAction[] = modeForm.quickActions
      .map((item) => {
        const label = String(item.label || "").trim();
        const prompt = String(item.prompt || "").trim();
        if (!label && !prompt) return null;
        return { label: label || prompt.slice(0, 24), prompt: prompt || label };
      })
      .filter((x): x is QuickAction => x !== null);

    pendingModeReloadRef.current = true;
    setModeForm((prev) => ({ ...prev, creatingNewMode: false, dirty: false }));

    if (modeId) {
      setModes((prev) =>
        prev.map((m) =>
          m.id === modeId
            ? {
                ...m,
                name: modeName,
                outputFormat,
                quickActions: quickActions.map((qa) => ({ ...qa })),
                isCustomized: m.isBuiltin ? true : m.isCustomized,
              }
            : m,
        ),
      );
      setActiveModeId(modeId);
    }

    sendToPython({
      action: "save_mode",
      id: modeId,
      name: modeName,
      outputFormat,
      quickActions,
    });
  };

  return (
    <>
      <div id="chat-view" hidden={settingsOpen} class="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div class="flex shrink-0 flex-col gap-1.5 px-2.5 pb-1.5 pt-2">
          <TopHeader
            modes={modes}
            activeModeId={activeModeId}
            lastContext={lastContext}
            t={t}
            onSelectMode={(modeId) => {
              setActiveModeId(modeId);
              sendToPython({ action: "select_mode", modeId });
            }}
            onEditActiveMode={() => {
              setActiveTab("modes");
              openSettings(true, activeModeId);
            }}
            onToggleSettings={() => openSettings(!settingsOpen)}
          />

          <EngineCard
            agents={agents}
            activeAgentId={activeAgentId}
            agentMenuOpen={agentMenuOpen}
            sessionOptions={sessionOptions}
            t={t}
            onSetAgentMenuOpen={setAgentMenuOpen}
            onSelectAgent={(agentId) => {
              setActiveAgentId(agentId);
              setSessionOptions(null);
              sendToPython({ action: "select_agent", agentId });
            }}
            onInstallAgent={(agentId) => sendToPython({ action: "install_agent", agentId })}
            onRefreshAgents={() => sendToPython({ action: "refresh_agents" })}
            onToggleAuth={() => {
              if (authState) {
                setAuthState(null);
              } else {
                setAuthEnvVar("");
                sendToPython({ action: "open_auth" });
              }
            }}
            onSelectModel={(value) => sendToPython({ action: "set_session_model", value })}
            onSelectThoughtLevel={(value) =>
              sendToPython({ action: "set_session_thought_level", value })
            }
          />

          <AuthPanel
            authState={authState}
            envVar={authEnvVar}
            apiKey={authApiKey}
            t={t}
            onEnvVarChange={setAuthEnvVar}
            onApiKeyChange={setAuthApiKey}
            onRefresh={() => sendToPython({ action: "refresh_auth" })}
            onClose={() => setAuthState(null)}
            onAuthenticateMethod={(agentId, methodId) =>
              sendToPython({ action: "authenticate_agent", agentId, methodId })
            }
            onSaveKey={() =>
              sendToPython({
                action: "save_agent_api_key",
                agentId: authState?.agentId || activeAgentId,
                envVar: authEnvVar.trim(),
                apiKey: authApiKey.trim(),
              })
            }
            onClearKey={() =>
              sendToPython({
                action: "save_agent_api_key",
                agentId: authState?.agentId || activeAgentId,
                clear: true,
              })
            }
            onRetry={() => sendToPython({ action: "retry_after_auth" })}
          />
        </div>

        <MessageList
          items={messages}
          t={t}
          onRespondPermission={handleRespondPermission}
          onApplyNotePatch={handleApplyNotePatch}
          onDismissNotePatch={handleDismissNotePatch}
          onApplyNewCard={handleApplyNewCard}
          onDismissNewCard={handleDismissNewCard}
        />

        <QuickActionsDock
          mode={activeModeObj}
          cardVariables={cardVariables}
          hasActiveCard={hasActiveCard}
          t={t}
          onTriggerAction={(action, idx, resolvedText) => {
            dispatchPrompt(action.prompt, {
              isTemplate: true,
              displayText: resolvedText,
              modeId: activeModeId,
              quickActionIndex: idx,
            });
          }}
        />

        <Composer
          value={promptInput}
          isStreaming={isStreaming}
          inputRef={promptInputRef}
          t={t}
          onChange={setPromptInput}
          onSend={() => {
            const value = promptInput;
            if (!value.trim()) return;
            setPromptInput("");
            dispatchPrompt(value);
          }}
          onCancel={() => {
            setMessages((prev) =>
              disablePendingPermissions(prev, t("permissionCancelledNote", "Cancelled")),
            );
            sendToPython({ action: "cancel_prompt" });
          }}
          onReset={() => {
            activeAssistantTurnIdRef.current = null;
            activeUserMsgIdRef.current = null;
            setMessages([]);
            setIsStreaming(false);
            sendToPython({ action: "reset_session" });
            promptInputRef.current?.focus();
          }}
        />
      </div>

      <SettingsView
        open={settingsOpen}
        activeTab={activeTab}
        notice={settingsNotice}
        language={language}
        languages={languages}
        modes={modes}
        projectForm={projectForm}
        promptsForm={promptsForm}
        modeForm={modeForm}
        cardVariables={cardVariables}
        hasActiveCard={hasActiveCard}
        noteTypeFields={noteTypeFields}
        activeNoteType={activeNoteType}
        t={t}
        onClose={() => openSettings(false)}
        onSelectTab={setActiveTab}
        onLanguageChange={(lang) => {
          setLanguage(lang);
          sendToPython({ action: "set_language", language: lang });
        }}
        onAutoAllowToolsChange={(checked) => {
          setProjectForm((prev) => ({ ...prev, autoAllowAllTools: checked }));
          sendToPython({ action: "set_permissions", autoAllowAllTools: checked });
        }}
        onConfirmNoteWriteChange={(checked) => {
          setProjectForm((prev) => ({ ...prev, requireConfirmNoteWrite: checked }));
          sendToPython({ action: "set_permissions", requireConfirmNoteWrite: checked });
        }}
        onAutoRolloverChange={(checked) => {
          setProjectForm((prev) => ({ ...prev, rolloverEnabled: checked }));
          sendToPython({ action: "set_session_rollover", enabled: checked });
        }}
        onSetCardContextInjection={(patch) => {
          setProjectForm((prev) => ({
            ...prev,
            cardContextInjectionEnabled:
              typeof patch.enabled === "boolean"
                ? patch.enabled
                : prev.cardContextInjectionEnabled,
            cardContextInjectionFields: Array.isArray(patch.fields)
              ? patch.fields
              : prev.cardContextInjectionFields,
          }));
          sendToPython({ action: "set_card_context_injection", ...patch });
        }}
        onSetMcpTools={(updates) => {
          setProjectForm((prev) => ({
            ...prev,
            mcpTools: prev.mcpTools.map((tool) =>
              Object.prototype.hasOwnProperty.call(updates, tool.name)
                ? { ...tool, enabled: Boolean(updates[tool.name]) }
                : tool,
            ),
          }));
          sendToPython({ action: "set_mcp_tools", tools: updates });
        }}
        onDeckInputChange={(deckName) => setProjectForm((prev) => ({ ...prev, deckName }))}
        onDeckSelectCommit={(deckName) =>
          sendToPython({ action: "select_settings_deck", deckName })
        }
        onProjectDirChange={(explicitProjectDir) =>
          setProjectForm((prev) => ({ ...prev, explicitProjectDir }))
        }
        onBrowseProjectDir={() =>
          sendToPython({ action: "browse_project_dir", deckName: projectForm.deckName })
        }
        onManageAuth={() => {
          setAuthEnvVar("");
          sendToPython({ action: "open_auth" });
        }}
        onResetProject={() => {
          setProjectForm((prev) => ({ ...prev, explicitProjectDir: "" }));
          sendToPython({
            action: "save_project_settings",
            deckName: projectForm.deckName,
            projectDir: "",
          });
        }}
        onSaveProject={() =>
          sendToPython({
            action: "save_project_settings",
            deckName: projectForm.deckName,
            projectDir: projectForm.explicitProjectDir,
          })
        }
        onPromptsChange={(patch) => setPromptsForm((prev) => ({ ...prev, ...patch }))}
        onSavePrompts={() =>
          sendToPython({
            action: "save_prompts",
            deckName: projectForm.deckName,
            globalAgentsPath: promptsForm.globalAgentsMdPath,
            globalAgentsMd: promptsForm.globalAgentsMd,
            projectAgentsMd: promptsForm.projectAgentsMd,
          })
        }
        onSelectModeToEdit={(modeId) => {
          const selected = modes.find((m) => m.id === modeId);
          if (selected) setModeForm((prev) => makeModeForm(selected, prev, false));
        }}
        onStartNewMode={() => {
          pendingModeReloadRef.current = false;
          setModeForm({
            editingModeId: "",
            creatingNewMode: true,
            name: "",
            outputFormat: "markdown",
            quickActions: [],
            activeQuickActionIndex: 0,
            dirty: false,
          });
        }}
        onUpdateModeForm={(updater) =>
          setModeForm((prev) =>
            typeof updater === "function" ? updater(prev) : { ...prev, ...updater },
          )
        }
        onSaveMode={handleSaveMode}
        onResetMode={() => {
          if (!modeForm.editingModeId) return;
          pendingModeReloadRef.current = true;
          setModeForm((prev) => ({ ...prev, dirty: false }));
          sendToPython({ action: "reset_builtin_mode", modeId: modeForm.editingModeId });
        }}
        onDeleteMode={() => {
          if (!modeForm.editingModeId) return;
          const targetId = modeForm.editingModeId;
          pendingModeReloadRef.current = true;
          setModeForm((prev) => ({ ...prev, editingModeId: "", dirty: false }));
          sendToPython({ action: "delete_mode", modeId: targetId });
        }}
      />
    </>
  );
}
