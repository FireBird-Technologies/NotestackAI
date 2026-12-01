import { ApiError } from "@notestack/shared/client";
import { notebooksApi } from "@notestack/shared/endpoints";
import { STARTERS } from "@notestack/shared/notebook";
import { streamSSE } from "@notestack/shared/stream";
import type { AnswerFeedback as Feedback, ChatAction, ChatArtifact, ChatPreset, Citation, Notebook } from "@notestack/shared/types";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Image } from "expo-image";
import { router } from "expo-router";
import { SymbolView } from "expo-symbols";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { FlatList, Keyboard, KeyboardAvoidingView, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { Pressable } from "@/ui/pressable";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/account/auth";
import { guestLimitReached } from "@/account/guest-limit";
import { planQuery } from "@/account/plan";
import { track } from "@/lib/analytics";
import { useBottomInset } from "@/lib/insets";
import { AnswerFeedback, NextStepPill, nextSteps } from "@/notebook/answer-feedback";
import { AnswerText } from "@/notebook/answer-text";
import { RingSpinner } from "@/ui/spinner";
import { colors, fonts, gutter, radius } from "@/ui/theme";
import { Loading } from "@/ui";
import { useUpgrade } from "@/account/upgrade";
import i18n, { flipX, tKey } from "@/i18n";

type Turn = {
  key: string;
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
  status?: string;
  savedId?: string; // a streamed answer's saved message: once the saved list has it, this turn gives way to it
  id?: string; // the saved message, once there is one: what a thumbs down is attached to
  feedback?: Feedback | null;
  topic?: string; // what the answer is about, named in the next-step suggestion under it
  action?: ChatAction; // a "create a report" answer: the settings it opened, to open again
};
type ChatQuota = { used: number; limit: number; left: number };

/** A streaming draft as shown: [n] markers (and a half-written "[12" at the end) are hidden until they are verified. */
function streamingText(draft: string): string {
  return draft.replace(/ ?\[\d+\]/g, "").replace(/ ?\[\d*$/, "");
}

/**
 * The text as it is revealed on screen: an answer that grows (streaming) runs out a few characters a frame, faster the
 * further behind it is, so bursts from the network read as an even flow. Anything else (a saved answer, the final one
 * with its markers) shows at once.
 */
function useSmoothText(text: string): string {
  const [shown, setShown] = useState(text);
  const shownRef = useRef(text);
  useEffect(() => {
    let frame = 0;
    const tick = () => {
      const cur = shownRef.current;
      if (cur === text) return;
      const next = text.startsWith(cur)
        ? text.slice(0, cur.length + Math.max(2, Math.ceil((text.length - cur.length) / 8)))
        : text;
      shownRef.current = next;
      setShown(next);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [text]);
  return shown;
}

/** Under a "create a report" answer: open those settings again (web: NotebookView's nbv-open-action). */
function OpenAction({ action, onOpen }: { action: ChatAction; onOpen: (kind: ChatArtifact, preset?: ChatPreset) => void }) {
  const icon = nextSteps().find((s) => s.kind === action.artifact)?.icon;
  const label = tKey(`chat.openSettings.${action.artifact}`, i18n.t("chat.openSettings.other"));
  return (
    <Pressable onPress={() => onOpen(action.artifact, action.settings)} accessibilityRole="button" accessibilityLabel={label} style={({ pressed }) => [styles.openAction, pressed && styles.openActionOn]}>
      {icon ? <Image source={icon} style={styles.openActionIcon} tintColor={colors.blue} /> : null}
      <Text style={styles.openActionText}>{label}</Text>
      <Text style={[styles.openActionArrow, flipX]}>→</Text>
    </Pressable>
  );
}

/** The notebook bar's height under the status bar, for keeping the ask bar above the keyboard. */
const BAR_HEIGHT = 60;
/** After a dropped stream: how often to look for the answer the server is still finishing, and for how long. */
const RECONNECT_EVERY_MS = 3000;
const RECONNECT_MS = 3 * 60_000;

/**
 * The Chat tab (web: NotebookView's chat pane): the open chat's turns, or the telescope and starter questions, the Free
 * plan's chat limit, and the ask bar. `chatId` null is a new chat; the first answer names it through `onStarted`.
 */
export function ChatTab({ notebook, chatId, onStarted, onNextStep, onNeedPosts }: {
  notebook: Notebook;
  chatId: string | null;
  onStarted: (id: string) => void;
  /** A next-step suggestion under the last answer was tapped: open that thing's settings. */
  /** Open a make's settings: a suggestion (defaults), or a "create a report" answer (`preset`: what was asked for). */
  onNextStep: (kind: ChatArtifact, preset?: ChatPreset) => void;
  /** No posts yet: a tap on the box opens the add-sources sheet (web: the read-only field's click). */
  onNeedPosts: () => void;
}) {
  const queryClient = useQueryClient();
  const upgrade = useUpgrade();
  const { user } = useAuth();
  const insets = useSafeAreaInsets();
  const bottomInset = useBottomInset();
  const asked = useRef(0); // numbers this screen's questions, for their turns' keys
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  // Free's chat questions: the latest answer's count, else the billing meter. null = unlimited.
  const [answerQuota, setAnswerQuota] = useState<ChatQuota | null | undefined>(undefined);
  const plan = useQuery(planQuery);
  const [keyboardUp, setKeyboardUp] = useState(false);

  useEffect(() => {
    const show = Keyboard.addListener("keyboardDidShow", () => setKeyboardUp(true));
    const hide = Keyboard.addListener("keyboardDidHide", () => setKeyboardUp(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  const messages = useQuery({
    queryKey: ["chat", chatId, "messages"],
    queryFn: () => notebooksApi.messages(chatId!),
    enabled: Boolean(chatId),
  });

  const meter = plan.data?.more_meters.find((m) => m.key === "chat_messages");
  const quota =
    answerQuota !== undefined
      ? answerQuota
      : meter && meter.limit >= 0
        ? { used: meter.used, limit: meter.limit, left: Math.max(meter.limit - meter.used, 0) }
        : null;
  const outOfChat = quota !== null && quota.left <= 0;
  const posts = notebook.documents.length;

  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  /** The chat's messages as saved now, never the cached list; null when they can't be reached. */
  const loadSaved = async (id: string) => {
    const queryKey = ["chat", id, "messages"];
    await queryClient.cancelQueries({ queryKey }); // a request from before the answer must not overwrite this one
    return queryClient.fetchQuery({ queryKey, queryFn: () => notebooksApi.messages(id), staleTime: 0 }).catch(() => null);
  };

  const ask = async (input: string) => {
    const text = input.trim();
    if (!text || busy) return;
    if (outOfChat) return upgrade(); // every try says so, starters and the send button too
    setQuestion("");
    setBusy(true);
    const n = ++asked.current;
    const answerKey = `answer-${n}`;
    setPending((t) => [...t, { key: `ask-${n}`, role: "user", text }, { key: answerKey, role: "assistant", text: "", status: i18n.t("chat.scanning") }]);
    const patch = (p: Partial<Turn>) => setPending((t) => t.map((x) => (x.key === answerKey ? { ...x, ...p } : x)));
    const savedBefore = messages.data?.length ?? 0;
    let draft = "";
    let answered = false;
    let reached = false; // the server started on this question, so it will finish it even if the stream drops
    let limited = false;
    let answerId: string | undefined;
    let newChatId: string | null = null;
    let last = false; // that was the last question of a guest's allowance
    let action: ChatAction | undefined; // "create a report": its settings open once the stream is done
    // Whether the saved list has this question's answer. The growth check: the same question may have been asked before.
    const holdsAnswer = (msgs: { id: string; role: string; text: string }[]) =>
      answerId
        ? msgs.some((m) => m.id === answerId)
        : msgs.length >= savedBefore + 2 && msgs.at(-1)?.role === "assistant" && msgs.at(-2)?.text === text;
    try {
      await streamSSE(
        `/api/notebooks/${notebook.id}/chat`,
        (event, data) => {
          const d = data as Record<string, unknown>;
          if (event === "status") {
            reached = true;
            if (d.chat_id) newChatId = d.chat_id as string;
            patch({ status: d.message as string });
          } else if (event === "step") {
            patch({ status: d.message as string });
          } else if (event === "delta") {
            draft += d.text as string;
            patch({ text: streamingText(draft), status: undefined });
          } else if (event === "reset") {
            draft = "";
            patch({ text: "" });
          } else if (event === "error") {
            answered = true;
            track("chat_error");
            patch({ text: d.message as string, status: undefined });
          } else if (event === "answer") {
            answered = true;
            track("chat_answer");
            answerId = d.message_id as string;
            action = (d.action as ChatAction | null | undefined) ?? undefined;
            patch({ text: d.text as string, citations: d.citations as Citation[], status: undefined, action, savedId: answerId });
            const left = d.quota as ChatQuota | null | undefined;
            if (left !== undefined) setAnswerQuota(left);
            last = Boolean(user?.is_guest && left && left.left <= 0);
          }
        },
        { method: "POST", body: JSON.stringify({ question: text, chat_id: chatId }) },
      );
    } catch (e) {
      // Out of chat messages: take the question back and say so. Plans change on the web, so there is no purchase button.
      if (e instanceof ApiError && e.status === 402) {
        limited = true;
        setPending((t) => t.filter((x) => x.key !== answerKey && !(x.role === "user" && x.text === text)));
        setQuestion(text);
        if (quota) setAnswerQuota({ used: quota.limit, limit: quota.limit, left: 0 });
      } else {
        if (__DEV__) console.warn("Chat stream failed", e);
        setAnswerQuota(undefined);
      }
    } finally {
      void queryClient.invalidateQueries({ queryKey: planQuery.queryKey });
      const saved = limited ? null : (newChatId ?? chatId);
      let msgs = saved ? await loadSaved(saved) : null;
      if (!answered && !limited) {
        // The stream dropped before the answer. The server carries on without it, so look for the saved answer. The
        // fetch comes before the deadline check: a phone back from the background gets one fresh look first.
        if (reached && saved) {
          patch({ status: i18n.t("chat.reconnecting") });
          const deadline = Date.now() + RECONNECT_MS;
          while (mounted.current && !(msgs && holdsAnswer(msgs)) && Date.now() < deadline) {
            await new Promise((resolve) => setTimeout(resolve, RECONNECT_EVERY_MS));
            msgs = await loadSaved(saved);
          }
        }
        if (msgs && holdsAnswer(msgs)) {
          track("chat_answer");
        } else {
          track("chat_error");
          patch({
            text: reached ? i18n.t("chat.unfinished") : i18n.t("chat.unreachable"),
            status: undefined,
          });
          // It never got there: nothing to find later, so the question is theirs to send again without retyping.
          if (!reached) setQuestion((q) => q || text);
        }
      }
      setBusy(false);
      if (saved) {
        await queryClient.invalidateQueries({ queryKey: ["notebook", notebook.id, "chats"] });
        if (newChatId && newChatId !== chatId) onStarted(newChatId);
        // Swap the streamed turns for the saved ones only once the saved list has them. If it couldn't be loaded, they
        // stay, and give way when it next arrives (see `settled` below).
        if (msgs && holdsAnswer(msgs)) {
          setPending([]);
          action ??= msgs.at(-1)?.action ?? undefined;
        } else if (msgs && msgs.length > savedBefore && msgs.at(-1)?.role === "user" && msgs.at(-1)?.text === text) {
          // Saved without an answer (research failed): the list shows the question, this turn says what went wrong.
          setPending((t) => t.filter((x) => x.key !== `ask-${n}`));
        }
      }
      // "Create a report": its settings open now, as on the web (after the stream, so the switch can't cut it short).
      if (last) guestLimitReached("chat_messages");
      else if (action) onNextStep(action.artifact, action.settings);
    }
  };

  if (chatId && messages.isPending && !pending.length) return <Loading />;

  // A streamed answer the saved list now holds gives way to it, with its question, so neither shows twice.
  const savedIds = new Set((messages.data ?? []).map((m) => m.id));
  const settled = new Set(pending.filter((t) => t.savedId && savedIds.has(t.savedId)).map((t) => t.key));
  const turns: Turn[] = [
    ...(messages.data ?? []).map((m) => ({ key: m.id, id: m.id, role: m.role, text: m.text, citations: m.citations, feedback: m.feedback, topic: m.topic, action: m.action ?? undefined })),
    ...pending.filter((t) => !settled.has(t.key) && !settled.has(t.key.replace("ask-", "answer-"))),
  ];
  const off = busy || !posts || outOfChat;
  // The next-step suggestion goes under the last answer only, once it is saved and nothing is being asked.
  const lastAnswer = [...turns].reverse().find((t) => t.role === "assistant");
  const steps = !busy && posts > 0 && lastAnswer?.id ? nextSteps(lastAnswer.topic) : null;

  const empty = (
    <View style={styles.empty}>
      <Image source={require("@/assets/images/create/telescope.png")} style={styles.telescope} tintColor={colors.blue} />
      <Text style={styles.emptyText}>
        {i18n.t("chat.emptyIntro", { count: posts })}
      </Text>
      {posts > 0
        ? STARTERS.map((english, i) => tKey(`chat.starters.${i}`, english)).map((s) => (
            <Pressable
              key={s}
              onPress={() => void ask(s)}
              disabled={busy || !posts}
              accessibilityRole="button"
              style={({ pressed }) => [styles.starter, pressed && styles.pressed]}>
              <Text style={styles.starterText}>{s}</Text>
            </Pressable>
          ))
        : null}
    </View>
  );

  return (
    <KeyboardAvoidingView
      style={styles.fill}
      // Padding on both: Android draws edge to edge, so the window no longer resizes for the keyboard by itself.
      behavior="padding"
      keyboardVerticalOffset={insets.top + BAR_HEIGHT}>
      <View style={styles.card}>
        {turns.length === 0 ? (
          <ScrollView contentContainerStyle={[styles.turns, styles.turnsEmpty]} keyboardDismissMode="interactive" keyboardShouldPersistTaps="handled">
            {empty}
          </ScrollView>
        ) : (
          // Inverted, newest first: it opens on the latest turn and stays pinned to it as an answer streams in or the
          // keyboard rises.
          <FlatList
            inverted
            data={[...turns].reverse()}
            keyExtractor={(t) => t.key}
            contentContainerStyle={styles.turns}
            keyboardDismissMode="interactive"
            keyboardShouldPersistTaps="handled"
            renderItem={({ item }) => (
              <TurnView
                turn={item}
                onOpen={onNextStep}
                next={item === lastAnswer && steps && !item.action ? <NextStepPill steps={steps} onPick={onNextStep} /> : undefined}
              />
            )}
          />
        )}
        {quota && quota.limit > 0 ? (
          <View style={styles.limit}>
            <View
              style={styles.track}
              accessibilityRole="progressbar"
              accessibilityLabel={i18n.t("chat.quotaLabel")}
              accessibilityValue={{ min: 0, max: quota.limit, now: Math.min(quota.used, quota.limit) }}>
              <View
                style={[
                  styles.bar,
                  { width: `${Math.min(100, (quota.used / quota.limit) * 100)}%` },
                  outOfChat ? styles.barOut : quota.left <= 3 ? styles.barLow : null,
                ]}
              />
            </View>
            <Text style={styles.limitText}>
              {i18n.t("chat.planLimit")}{" "}
              <Text style={styles.limitCount}>
                {Math.min(quota.used, quota.limit)}/{quota.limit}
              </Text>{" "}
              ·{" "}
              <Text style={styles.upgrade} onPress={() => upgrade()} accessibilityRole="link">
                {i18n.t("chat.upgrade")}
              </Text>
            </Text>
          </View>
        ) : null}
        <View style={[styles.ask, { marginBottom: keyboardUp ? 12 : Math.max(bottomInset, 12) }]}>
          <TextInput
            style={styles.input}
            value={question}
            onChangeText={setQuestion}
            placeholder={
              outOfChat ? i18n.t("chat.limitReached") : posts ? i18n.t("chat.placeholder") : i18n.t("chat.addPosts")
            }
            placeholderTextColor={colors.text3}
            multiline
            editable={!off}
            accessibilityLabel={i18n.t("chat.askLabel")}
          />
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={busy ? i18n.t("chat.researching") : i18n.t("chat.sendMessage")}
            onPress={() => void ask(question)}
            disabled={off || !question.trim()}
            style={({ pressed }) => [styles.send, (off || !question.trim()) && !busy && styles.sendOff, pressed && styles.pressed]}>
            {busy ? (
              <RingSpinner size={20} color={colors.white} />
            ) : (
              <SymbolView name={{ ios: "arrow.up", android: "arrow_upward" }} size={20} weight="semibold" tintColor={colors.white} />
            )}
          </Pressable>
          {/* A field that can't be typed in takes no taps of its own: this catches them, to add posts or upgrade first. */}
          {!posts ? <Pressable silent onPress={onNeedPosts} accessibilityRole="button" accessibilityLabel={i18n.t("chat.addPosts")} style={StyleSheet.absoluteFill} /> : null}
          {posts && outOfChat && !busy ? <Pressable silent onPress={() => upgrade()} accessibilityRole="button" accessibilityLabel={i18n.t("chat.limitSeePlans")} style={StyleSheet.absoluteFill} /> : null}
        </View>
      </View>
    </KeyboardAvoidingView>
  );
}

/**
 * One turn: the question on the right in blue; the answer full width with its citations, then copy and thumbs down
 * (and `next`, the last answer's suggested next step) under it.
 */
/** A citation's post, opened over the notebook. A chat citation has no post to open. */
const openCitation = (c: Citation) =>
  c.document_id &&
  router.push({
    pathname: "/notebooks/post/[id]",
    params: { id: c.document_id, start: String(c.line_start), end: String(c.line_end) },
  });

function TurnView({ turn, next, onOpen }: { turn: Turn; next?: ReactNode; onOpen: (kind: ChatArtifact, preset?: ChatPreset) => void }) {
  const [open, setOpen] = useState(false);
  const text = useSmoothText(turn.text);
  if (turn.role === "user") {
    return (
      <View style={styles.mine}>
        <Text style={styles.mineText} selectable>
          {turn.text}
        </Text>
      </View>
    );
  }
  const sources = turn.citations ?? [];
  return (
    <View style={styles.answer}>
      {turn.status ? (
        <View style={styles.statusRow}>
          <RingSpinner size={16} />
          <Text style={styles.status}>{turn.status}...</Text>
        </View>
      ) : null}
      {text ? <AnswerText text={text} citations={sources} onCite={openCitation} /> : null}
      {sources.length > 0 ? (
        <View style={styles.sources}>
          <Pressable onPress={() => setOpen((o) => !o)} accessibilityRole="button" accessibilityLabel={i18n.t("chat.citationsCount", { count: sources.length })} accessibilityState={{ expanded: open }} style={styles.sourcesHead}>
            <Text style={styles.sourcesLabel}>{i18n.t("chat.citations")}</Text>
            <View style={styles.count}>
              <Text style={styles.countText}>{sources.length}</Text>
            </View>
            <SymbolView
              name={open ? { ios: "chevron.up", android: "expand_less" } : { ios: "chevron.down", android: "expand_more" }}
              size={12}
              tintColor={colors.text3}
            />
          </Pressable>
          {open
            ? sources.map((c) => (
                <Pressable
                  key={`${c.marker}-${c.path}-${c.line_start}`}
                  disabled={!c.document_id}
                  onPress={() => openCitation(c)}
                  style={({ pressed }) => [styles.source, pressed && styles.pressed]}>
                  <Text style={styles.sourceMarker}>[{c.marker}]</Text>
                  <View style={styles.sourceText}>
                    <Text style={styles.sourceTitle} numberOfLines={2}>
                      {c.title}
                    </Text>
                    {c.kind === "chat" ? (
                      <Text style={styles.sourceMeta}>{i18n.t("chat.earlierChats")}</Text>
                    ) : (
                      <Text style={styles.sourceMeta}>
                        lines {c.line_start}–{c.line_end}
                      </Text>
                    )}
                  </View>
                </Pressable>
              ))
            : null}
        </View>
      ) : null}
      {turn.action && turn.text && !turn.status ? <OpenAction action={turn.action} onOpen={onOpen} /> : null}
      {turn.id && turn.text && !turn.status ? <AnswerFeedback key={turn.id} messageId={turn.id} initial={turn.feedback} text={turn.text} extra={next} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  openAction: {
    alignSelf: "flex-start",
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    height: 40,
    paddingLeft: 14,
    paddingRight: 16,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "rgba(33, 124, 255, 0.35)",
    backgroundColor: "rgba(33, 124, 255, 0.05)",
  },
  openActionOn: { borderColor: "rgba(33, 124, 255, 0.6)", backgroundColor: "rgba(33, 124, 255, 0.1)" },
  openActionIcon: { width: 16, height: 16 },
  openActionText: { color: colors.text, fontSize: 15, fontWeight: "600" },
  openActionArrow: { color: colors.text, fontSize: 15, opacity: 0.6 },
  card: {
    flex: 1,
    marginHorizontal: 10,
    marginTop: 10,
    borderRadius: radius.lg,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: "rgba(10, 12, 18, 0.72)",
    overflow: "hidden",
  },
  turns: { padding: gutter, gap: 18 },
  turnsEmpty: { flexGrow: 1, justifyContent: "center" },
  empty: { alignItems: "center", gap: 14, paddingHorizontal: 8 },
  telescope: { width: 34, height: 34 },
  emptyText: { color: colors.text2, fontSize: 17, lineHeight: 25, textAlign: "center" },
  starter: {
    alignSelf: "stretch",
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.lineStrong,
    backgroundColor: colors.surface,
  },
  starterText: { color: colors.text, fontSize: 16, lineHeight: 23 },
  mine: {
    alignSelf: "flex-end",
    maxWidth: "85%",
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: radius.md,
    borderBottomRightRadius: 6,
    backgroundColor: colors.blue,
  },
  mineText: { color: colors.white, fontSize: 16, lineHeight: 23 },
  answer: { gap: 10 },
  statusRow: { flexDirection: "row", alignItems: "center", gap: 8 },
  status: { color: colors.text3, fontFamily: fonts.mono, fontSize: 13 },
  sources: { gap: 6, paddingTop: 10, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.lineStrong },
  sourcesHead: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 4 },
  sourcesLabel: { color: colors.text2, fontSize: 15 },
  count: {
    minWidth: 22,
    height: 22,
    paddingHorizontal: 6,
    borderRadius: 11,
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 1,
    borderColor: colors.blue,
    backgroundColor: colors.blue10,
  },
  countText: { color: colors.text, fontSize: 12, fontWeight: "600" },
  source: {
    flexDirection: "row",
    gap: 10,
    padding: 10,
    borderRadius: radius.sm,
    borderWidth: 1,
    borderColor: colors.line,
    backgroundColor: colors.surface,
  },
  sourceMarker: { color: colors.blue, fontFamily: fonts.mono, fontSize: 12.5 },
  sourceText: { flex: 1, gap: 2 },
  sourceTitle: { color: colors.text, fontSize: 14.5, lineHeight: 20 },
  sourceMeta: { color: colors.text3, fontFamily: fonts.mono, fontSize: 11.5 },
  limit: { alignItems: "flex-end", gap: 8, paddingHorizontal: gutter + 8, paddingTop: 14, paddingBottom: 6 },
  track: { alignSelf: "stretch", marginLeft: "30%", height: 4, borderRadius: 2, backgroundColor: colors.surface2, overflow: "hidden" },
  bar: { height: 4, borderRadius: 2, backgroundColor: colors.blue },
  barLow: { backgroundColor: "#f5b041" },
  barOut: { backgroundColor: colors.danger },
  limitText: { color: colors.text3, fontSize: 13.5 },
  limitCount: { color: colors.text, fontWeight: "600" },
  upgrade: { color: colors.text, textDecorationLine: "underline", textDecorationColor: colors.blue },
  ask: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: 8,
    marginHorizontal: 14,
    marginTop: 18,
    padding: 6,
    paddingLeft: 18,
    borderRadius: 30,
    borderWidth: 1,
    borderColor: colors.lineStrong,
    backgroundColor: colors.surface,
  },
  input: { flex: 1, maxHeight: 120, minHeight: 44, color: colors.text, fontSize: 16, paddingTop: 12, paddingBottom: 12 },
  send: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.blue,
    boxShadow: "0 0 18px rgba(33, 124, 255, 0.45)",
  },
  sendOff: { opacity: 0.5 },
  pressed: { opacity: 0.75 },
});
