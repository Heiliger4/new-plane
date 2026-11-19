import { API_BASE_URL } from "@plane/constants";
import { APIService } from "@/services/api.service";

export type TAssistantConversation = { id: string; title: string; last_message_at: string };

export type TAssistantMessage = { id: string; role: "user" | "assistant"; text: string; created_at: string };

/** `stopped` when the question was stopped before its answer was ready (nothing is saved then). */
export type TAssistantAnswer =
  | { stopped?: false; reply: string; conversation: TAssistantConversation }
  | { stopped: true };

/** One part of an answer read aloud: base64 audio, and how many parts the whole answer has. */
export type TAssistantSpeech = { part: number; parts: number; mime_type: string; audio: string };

/** What arrives while Griffin writes its answer (see `askStream`). */
export type TAssistantStreamEvent = { type: "delta"; text: string } | { type: "reset" } | { type: "lookup" };

type TAssistantStreamLine =
  | TAssistantStreamEvent
  | { type: "done"; reply: string; conversation: TAssistantConversation }
  | { type: "stopped" }
  | { type: "error"; error: string };

export type TAssistantRule = { id: string; title: string; content: string; is_active: boolean; updated_at: string };

export type TAssistantRuleInput = Partial<Pick<TAssistantRule, "title" | "content" | "is_active">>;

/** Griffin, the C-Suite's read-only AI assistant: questions, saved conversations and the admins' knowledge base. */
export class CEOAssistantService extends APIService {
  constructor() {
    super(API_BASE_URL);
  }

  private base(workspaceSlug: string) {
    return `/api/workspaces/${workspaceSlug}/assistant`;
  }

  private unwrap<T>(request: Promise<{ data: T }>): Promise<T> {
    return request
      .then((response) => response?.data)
      .catch((error) => {
        throw error?.response?.data;
      });
  }

  /** `requestId` names this question so `stop` can give it up; `signal` cancels the wait in the browser. */
  ask(
    workspaceSlug: string,
    question: string,
    conversationId: string | null,
    options: { requestId: string; signal: AbortSignal }
  ): Promise<TAssistantAnswer> {
    return this.unwrap(
      this.post(
        `${this.base(workspaceSlug)}/ask/`,
        { question, conversation_id: conversationId ?? undefined, request_id: options.requestId },
        { signal: options.signal }
      )
    );
  }

  /**
   * Like `ask`, but the answer is shown while it's written: `onEvent` gets each piece (`delta`), a `reset` when the
   * text so far must be dropped, and `lookup` while Griffin looks something up. Rejects with `{ error }` like `ask`.
   * Uses fetch, not axios, because only fetch can read a response as it arrives.
   */
  async askStream(
    workspaceSlug: string,
    question: string,
    conversationId: string | null,
    options: { requestId: string; signal: AbortSignal; onEvent: (event: TAssistantStreamEvent) => void }
  ): Promise<TAssistantAnswer> {
    const response = await fetch(`${API_BASE_URL}${this.base(workspaceSlug)}/ask/stream/`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        conversation_id: conversationId ?? undefined,
        request_id: options.requestId,
      }),
      signal: options.signal,
    });
    if (!response.ok || !response.body) {
      const failure = (await response.json().catch(() => null)) as { error?: string } | null;
      throw { error: failure?.error };
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffered = "";
    for (;;) {
      // oxlint-disable-next-line no-await-in-loop -- the pieces are read one after another as they arrive
      const { value, done } = await reader.read();
      if (done) break;
      buffered += value;
      const lines = buffered.split("\n");
      buffered = lines.pop() ?? "";
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line) as TAssistantStreamLine;
        if (event.type === "done") return { reply: event.reply, conversation: event.conversation };
        if (event.type === "stopped") return { stopped: true };
        if (event.type === "error") throw { error: event.error };
        options.onEvent(event);
      }
    }
    // the stream ended without an answer (the connection dropped)
    throw { error: undefined };
  }

  stop(workspaceSlug: string, requestId: string): Promise<void> {
    return this.unwrap(this.post(`${this.base(workspaceSlug)}/stop/`, { request_id: requestId }));
  }

  /** Part `part` (0 first) of the answer `text` (its Markdown), said aloud by Griffin's voice. */
  speak(workspaceSlug: string, text: string, part: number, signal: AbortSignal): Promise<TAssistantSpeech> {
    return this.unwrap(this.post(`${this.base(workspaceSlug)}/speak/`, { text, part }, { signal }));
  }

  /** A spoken question (Amharic, English or both) as text, to check before it's sent. */
  transcribe(workspaceSlug: string, audio: Blob, signal: AbortSignal): Promise<{ text: string }> {
    const data = new FormData();
    data.append("audio", audio, "question");
    return this.unwrap(
      this.post(`${this.base(workspaceSlug)}/transcribe/`, data, {
        headers: { "Content-Type": "multipart/form-data" },
        signal,
      })
    );
  }

  listConversations(workspaceSlug: string): Promise<TAssistantConversation[]> {
    return this.unwrap(this.get(`${this.base(workspaceSlug)}/conversations/`));
  }

  getConversation(
    workspaceSlug: string,
    conversationId: string
  ): Promise<TAssistantConversation & { messages: TAssistantMessage[] }> {
    return this.unwrap(this.get(`${this.base(workspaceSlug)}/conversations/${conversationId}/`));
  }

  renameConversation(workspaceSlug: string, conversationId: string, title: string): Promise<TAssistantConversation> {
    return this.unwrap(this.patch(`${this.base(workspaceSlug)}/conversations/${conversationId}/`, { title }));
  }

  deleteConversation(workspaceSlug: string, conversationId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.base(workspaceSlug)}/conversations/${conversationId}/`));
  }

  listRules(workspaceSlug: string): Promise<TAssistantRule[]> {
    return this.unwrap(this.get(`${this.base(workspaceSlug)}/rules/`));
  }

  createRule(workspaceSlug: string, data: TAssistantRuleInput): Promise<TAssistantRule> {
    return this.unwrap(this.post(`${this.base(workspaceSlug)}/rules/`, data));
  }

  updateRule(workspaceSlug: string, ruleId: string, data: TAssistantRuleInput): Promise<TAssistantRule> {
    return this.unwrap(this.patch(`${this.base(workspaceSlug)}/rules/${ruleId}/`, data));
  }

  deleteRule(workspaceSlug: string, ruleId: string): Promise<void> {
    return this.unwrap(this.delete(`${this.base(workspaceSlug)}/rules/${ruleId}/`));
  }
}

export const ceoAssistantService = new CEOAssistantService();
