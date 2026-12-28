export type AuthSource =
  | "none"
  | "magpie_connected"
  | "magpie_offline"
  | "local_cli"
  | "saved_key"
  | "env_var"
  | "session"
  | string;

export interface LanguageOption {
  code: string;
  label: string;
}

export interface QuickAction {
  label: string;
  prompt: string;
}

export type RawQuickAction = string | { label?: string; name?: string; prompt?: string; content?: string };

export interface StudyMode {
  id: string;
  name: string;
  outputFormat?: string;
  isBuiltin?: boolean;
  isCustomized?: boolean;
  quickActions?: RawQuickAction[];
}

export interface AgentItem {
  id: string;
  name: string;
  available: boolean;
  loggedIn?: boolean;
  authSource?: AuthSource;
  authAccount?: string;
  canInstall?: boolean;
  installing?: boolean;
}

export interface CardVariable {
  name: string;
  token: string;
  kind: "field" | "builtin" | string;
  value: string;
  preview: string;
  hasValue: boolean;
}

export interface CardContext {
  deckName?: string;
  cardId?: number | string;
  phase?: string;
  projectDir?: string;
  noteTypeFields?: Record<string, string[]>;
  activeNoteType?: string;
  cardVariables?: CardVariable[];
  hasActiveCard?: boolean;
}

export interface SessionOptionChoice {
  value: string;
  name?: string;
  description?: string;
  group?: string;
}

export interface SessionOptionControl {
  currentValue?: string;
  options?: SessionOptionChoice[];
}

export interface AgentCapabilities {
  checked?: boolean;
  audioInput?: boolean;
  imageInput?: boolean;
}

export interface SessionOptionsPayload {
  agentId?: string;
  loading?: boolean;
  updating?: boolean;
  model?: SessionOptionControl | null;
  thoughtLevel?: SessionOptionControl | null;
  capabilities?: AgentCapabilities | null;
}

export interface AudioAttachment {
  data: string;
  mimeType: string;
  durationMs?: number;
}

export interface AudioBlock {
  mimeType: string;
  data: string;
}

export interface AudioClipPayload {
  clipId: string;
  label?: string;
  text?: string;
  lang?: string;
  speed?: number;
  mediaFile?: string;
  hideTranscript?: boolean;
  autoPlay?: boolean;
  placement?: "before" | "after" | string;
}

export interface AuthMethodInfo {
  id: string;
  name?: string;
  description?: string;
  authType?: string;
}

export interface AuthStatePayload {
  agentId?: string;
  agentName?: string;
  loggedIn?: boolean;
  authSource?: AuthSource;
  authAccount?: string;
  hasSavedKey?: boolean;
  envVar?: string;
  required?: boolean;
  reason?: string;
  hasPendingPrompt?: boolean;
  authenticatingMethodId?: string;
  methods?: AuthMethodInfo[];
}

export interface McpToolSetting {
  name: string;
  category: "read" | "control" | "write" | string;
  mutatesCollection: boolean;
  enabled: boolean;
  description: string;
}

export interface SettingsStatePayload {
  language?: string;
  resolvedLanguage?: string;
  languages?: LanguageOption[];
  decks?: string[];
  deckName?: string;
  explicitProjectDir?: string;
  resolvedProjectDir?: string;
  globalAgentsMdPath?: string;
  resolvedGlobalAgentsMdPath?: string;
  globalAgentsMd?: string;
  projectAgentsMdPath?: string;
  projectAgentsMd?: string;
  autoAllowAllTools?: boolean;
  requireConfirmNoteWrite?: boolean;
  rolloverEnabled?: boolean;
  cardContextInjectionEnabled?: boolean;
  cardContextInjectionFields?: string[];
  mcpTools?: McpToolSetting[];
  cardVariables?: CardVariable[];
  hasActiveCard?: boolean;
  noteTypeFields?: Record<string, string[]>;
  activeNoteType?: string;
}

export interface PermissionOption {
  optionId: string;
  name?: string;
  kind?: string;
}

export interface PermissionRequestPayload {
  requestId: string;
  title?: string;
  options?: PermissionOption[];
}

export interface FieldPatch {
  fieldName?: string;
  diff?: string;
  before?: string;
  after?: string;
}

export interface NotePatchProposalPayload {
  proposalId: string;
  noteId?: number | string;
  reason?: string;
  fieldPatches?: FieldPatch[];
  addTags?: string[];
  status?: string;
  placement?: "before" | "after" | string;
}

export interface NewCardProposalPayload {
  proposalId: string;
  deckName?: string;
  noteType?: string;
  reason?: string;
  fields?: Record<string, unknown>;
  status?: string;
}

export interface ActivityStep {
  key: string;
  kind: "thought" | "tool";
  title: string;
  detail: string;
  status: "running" | "completed" | "failed";
}

export interface InjectedCardField {
  name: string;
  value: string;
}

export interface InjectedCardContextPayload {
  cardId?: number | string;
  noteId?: number | string;
  deckName?: string;
  noteType?: string;
  phase?: string;
  fields: InjectedCardField[];
}

export interface UserMessageItem {
  id: string;
  kind: "user";
  text: string;
  injectedContext?: InjectedCardContextPayload | null;
  audio?: AudioAttachment | null;
}

export interface SystemMessageItem {
  id: string;
  kind: "system";
  text: string;
}

export interface ErrorMessageItem {
  id: string;
  kind: "error";
  text: string;
}

export interface AssistantTurnItem {
  id: string;
  kind: "assistant";
  pending: boolean;
  statusText: string;
  activitySteps: ActivityStep[];
  bodyMarkdown: string;
  audioBlocks: AudioBlock[];
  mutedNotice: string;
  hasReplyText: boolean;
}

export interface AudioClipItem {
  id: string;
  kind: "audio_clip";
  clipId: string;
  label: string;
  text: string;
  lang: string;
  speed: number;
  mediaFile: string;
  hideTranscript: boolean;
}

export interface PermissionCardItem {
  id: string;
  kind: "permission";
  requestId: string;
  title: string;
  options: PermissionOption[];
  pending: boolean;
  resultText: string;
}

export interface NotePatchProposalItem {
  id: string;
  kind: "note_patch_proposal";
  proposalId: string;
  noteId: string;
  reason: string;
  fieldPatches: FieldPatch[];
  addTags: string[];
  status: string;
  errorText: string;
  submitting: boolean;
}

export interface NewCardProposalItem {
  id: string;
  kind: "new_card_proposal";
  proposalId: string;
  deckName: string;
  noteType: string;
  reason: string;
  fields: Record<string, string>;
  status: string;
  errorText: string;
  submitting: boolean;
}

export type ChatItem =
  | UserMessageItem
  | SystemMessageItem
  | ErrorMessageItem
  | AssistantTurnItem
  | AudioClipItem
  | PermissionCardItem
  | NotePatchProposalItem
  | NewCardProposalItem;

export type SettingsTab = "project" | "prompts" | "modes";

export interface SidebarEvent {
  type: string;
  payload?: Record<string, unknown>;
}

export type FrontendCommand =
  | { action: "ready" }
  | { action: "select_mode"; modeId: string }
  | { action: "select_agent"; agentId: string }
  | { action: "install_agent"; agentId: string }
  | { action: "refresh_agents" }
  | { action: "set_session_model"; value: string }
  | { action: "set_session_thought_level"; value: string }
  | { action: "open_auth" }
  | { action: "refresh_auth" }
  | { action: "authenticate_agent"; agentId?: string; methodId: string }
  | { action: "save_agent_api_key"; agentId?: string; envVar?: string; apiKey?: string; clear?: boolean }
  | { action: "retry_after_auth" }
  | { action: "reset_session" }
  | { action: "cancel_prompt" }
  | {
      action: "send_prompt";
      text: string;
      isTemplate: boolean;
      modeId?: string;
      quickActionIndex?: number;
      audio?: AudioAttachment;
    }
  | {
      action: "play_audio";
      clipId?: string;
      text?: string;
      lang?: string;
      speed?: number;
      mediaFile?: string;
    }
  | { action: "stop_audio" }
  | { action: "start_audio_record" }
  | { action: "stop_audio_record" }
  | { action: "cancel_audio_record" }
  | { action: "respond_permission"; requestId: string; optionId: string; cancelled: boolean }
  | { action: "apply_note_patch"; proposalId: string }
  | { action: "dismiss_note_patch"; proposalId: string }
  | { action: "apply_new_card"; proposalId: string }
  | { action: "dismiss_new_card"; proposalId: string }
  | { action: "open_settings" }
  | { action: "set_language"; language: string }
  | { action: "set_permissions"; autoAllowAllTools?: boolean; requireConfirmNoteWrite?: boolean }
  | { action: "set_mcp_tools"; tools: Record<string, boolean> }
  | { action: "set_session_rollover"; enabled: boolean }
  | { action: "set_card_context_injection"; enabled?: boolean; fields?: string[] }
  | { action: "select_settings_deck"; deckName: string }
  | { action: "browse_project_dir"; deckName: string }
  | { action: "save_project_settings"; deckName: string; projectDir: string }
  | {
      action: "save_prompts";
      deckName: string;
      globalAgentsPath: string;
      globalAgentsMd: string;
      projectAgentsMd: string;
    }
  | { action: "save_mode"; id: string; name: string; outputFormat: string; quickActions: QuickAction[] }
  | { action: "reset_builtin_mode"; modeId: string }
  | { action: "delete_mode"; modeId: string };

export type TranslateFn = (key: string, fallback?: string) => string;
