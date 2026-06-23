/**
 * 8D Assistant — Main Task Pane Application
 *
 * Root React component for the PowerPoint task pane.
 * Manages step detection, conversation state, and draft insertion.
 */

import "./taskpane.css";
import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  FluentProvider,
  webLightTheme,
  Text,
  Button,
  Textarea,
  ProgressBar,
  Badge,
  Spinner,
  Dropdown,
  Option,
} from "@fluentui/react-components";
import {
  SendRegular,
  ChevronUpRegular,
  ChevronDownRegular,
} from "@fluentui/react-icons";
import ReactMarkdown from "react-markdown";
import {
  getActiveSlideText,
  getCurrentSlideIndex,
  insertTextIntoSlide,
  onSlideSelectionChanged,
  getFileAsBase64,
} from "../utils/office";

// Backend API base URL — injected at build time by webpack DefinePlugin (see webpack.config.js).
// Set the build-time value via addin/.env (API_BASE=...) or the API_BASE shell env var.
declare const __API_BASE__: string;
const API_BASE: string = __API_BASE__;

// All 8D steps for navigator and dropdown
const ALL_STEPS = [
  { key: "D0", label: "Preparation / Emergency Response" },
  { key: "D1", label: "Team Formation" },
  { key: "D2", label: "Problem Description / Statement" },
  { key: "D3", label: "Root Cause Analysis" },
  { key: "D4", label: "Escape Point / Detection" },
  { key: "D5", label: "Permanent Corrective Action" },
  { key: "D6", label: "Implementation & Validation" },
  { key: "D7", label: "Preventive Action / Systemic" },
  { key: "D8", label: "Closure / Team Recognition" },
];

// AI personas (FR-002) — UI labels match backend keys in golden_prompts.yaml.
// "Auto" lets the backend pick a persona based on the current step.
const PERSONAS = [
  { key: "interviewer", label: "Interviewer" },
  { key: "analyst", label: "Analyst" },
  { key: "verifier", label: "Verifier" },
  { key: "coach", label: "Coach" },
];

interface PersonaInfo {
  key: string;
  label: string;
  source: "auto" | "override" | "fallback";
}

interface StepDetection {
  step: string;
  label: string;
  confidence: number;
}

interface StepCandidate {
  step: string;
  label: string;
  confidence: number;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  hasDraft?: boolean;
  draftContent?: string;
  persona?: PersonaInfo;
}

const App: React.FC = () => {
  const [slideText, setSlideText] = useState<string>("");
  const [detection, setDetection] = useState<StepDetection | null>(null);
  const [completeness, setCompleteness] = useState<number>(0);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [slideLoading, setSlideLoading] = useState<boolean>(false);
  const [parsedSlides, setParsedSlides] = useState<Record<number, string>>({});
  const parsedSlidesRef = useRef<Record<number, string>>({});
  const [fileParsed, setFileParsed] = useState<boolean>(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  // Step override state
  const [stepOverride, setStepOverride] = useState<string | null>(null);
  // Ambiguity resolution state
  const [candidates, setCandidates] = useState<StepCandidate[]>([]);
  const [showCandidates, setShowCandidates] = useState<boolean>(false);
  const [selectedCandidate, setSelectedCandidate] = useState<string | null>(null);
  // Navigator visibility
  const [showNavigator, setShowNavigator] = useState<boolean>(false);
  // Draft editing state — tracks which message's draft is in inline-edit mode
  const [editingDraftIndex, setEditingDraftIndex] = useState<number | null>(null);
  const [editingDraftContent, setEditingDraftContent] = useState<string>("");
  // AI persona override (FR-002) — null means "let backend auto-pick by step"
  const [personaOverride, setPersonaOverride] = useState<string | null>(null);
  // Last persona returned by the backend, used to show what's currently active
  const [activePersona, setActivePersona] = useState<PersonaInfo | null>(null);

  /**
   * Auto-scroll chat to the bottom when new messages arrive.
   */
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  /**
   * Parse the full PPTX file via the backend to extract all text
   * including tables, grouped shapes, etc.
   */
  const parseFullFile = useCallback(async (): Promise<Record<number, string>> => {
    try {
      console.log("Parsing full PPTX file...");
      const base64 = await getFileAsBase64();
      const response = await fetch(`${API_BASE}/parse-file`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ file_base64: base64 }),
      });
      if (!response.ok) {
        console.error("File parse failed:", response.status);
        return {};
      }
      const data = await response.json();
      const slideMap: Record<number, string> = {};
      for (const slide of data.slides) {
        slideMap[slide.slide_index] = slide.text;
      }
      parsedSlidesRef.current = slideMap;
      setParsedSlides(slideMap);
      setFileParsed(true);
      console.log(`Parsed ${data.total_slides} slides from PPTX`);
      return slideMap;
    } catch (error) {
      console.error("Failed to parse PPTX file:", error);
      return {};
    }
  }, []);

  /**
   * Read the current slide text — uses parsed PPTX data if available,
   * falls back to Office.js shape reading.
   */
  const readSlide = useCallback(async (): Promise<string> => {
    setSlideLoading(true);
    try {
      // Try parsed PPTX data first (includes tables)
      const slideIndex = await getCurrentSlideIndex();
      if (parsedSlidesRef.current[slideIndex]) {
        const text = parsedSlidesRef.current[slideIndex];
        setSlideText(text);
        return text;
      }

      // Fallback to Office.js (text shapes only)
      const text = await getActiveSlideText();
      setSlideText(text);
      return text;
    } catch (error) {
      console.error("Failed to read slide:", error);
      return "";
    } finally {
      setSlideLoading(false);
    }
  }, []);

  /**
   * Analyze the current slide content for step detection and completeness.
   * When confidence is low, fetches candidate steps for disambiguation.
   */
  const analyzeSlide = useCallback(async (text?: string) => {
    const slideContent = text ?? (await readSlide());
    if (!slideContent) {
      setDetection(null);
      setCompleteness(0);
      setCandidates([]);
      setShowCandidates(false);
      return;
    }

    try {
      const response = await fetch(`${API_BASE}/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slide_text: slideContent }),
      });
      if (!response.ok) {
        console.error("Analyze failed:", response.status);
        return;
      }
      const data = await response.json();
      setDetection(data.detection);
      setCompleteness(data.completeness.score);

      // Reset override when slide changes
      setStepOverride(null);
      setSelectedCandidate(null);

      // If low confidence, fetch candidates for disambiguation
      if (data.detection.confidence < 0.5) {
        try {
          const candResp = await fetch(`${API_BASE}/candidates`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ slide_text: slideContent }),
          });
          if (candResp.ok) {
            const cands = await candResp.json();
            setCandidates(cands);
            setShowCandidates(true);
          }
        } catch (err) {
          console.error("Failed to fetch candidates:", err);
        }
      } else {
        setCandidates([]);
        setShowCandidates(false);
      }
    } catch (error) {
      console.error("Failed to analyze slide:", error);
    }
  }, [readSlide]);

  /**
   * Send a chat message to the 8D coaching agent.
   */
  const sendMessage = async () => {
    if (!input.trim()) return;

    const userMessage: ChatMessage = { role: "user", content: input };
    setMessages((prev) => [...prev, userMessage]);
    const currentInput = input;
    setInput("");
    setLoading(true);

    // Read fresh slide text before sending
    const currentSlideText = await readSlide();

    try {
      const response = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: currentInput,
          slide_text: currentSlideText,
          session_id: sessionId,
          step_override: stepOverride,
          persona_override: personaOverride,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => null);
        throw new Error(errorData?.detail || `HTTP ${response.status}`);
      }

      const data = await response.json();

      setSessionId(data.session_id);
      if (data.step) {
        setDetection(data.step);
      }
      if (data.persona) {
        setActivePersona(data.persona as PersonaInfo);
      }

      const assistantMessage: ChatMessage = {
        role: "assistant",
        content: data.message,
        hasDraft: data.has_draft,
        draftContent: data.draft_content,
        persona: data.persona as PersonaInfo | undefined,
      };
      setMessages((prev) => [...prev, assistantMessage]);
    } catch (error) {
      console.error("Failed to send message:", error);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Connection error: ${error instanceof Error ? error.message : "Unable to reach backend"}. Is the backend running on ${API_BASE}?`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  /**
   * Insert AI-suggested draft content into the active slide.
   * Requires explicit user action (Insert button click).
   */
  const insertDraft = async (content: string) => {
    try {
      await insertTextIntoSlide(content);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Draft inserted into the slide." },
      ]);
    } catch (error) {
      console.error("Insert failed:", error);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Failed to insert draft into slide." },
      ]);
    }
  };

  /**
   * Discard an AI-suggested draft from a message. Keeps the assistant
   * response visible but removes the inline draft card.
   */
  const discardDraft = (index: number) => {
    setMessages((prev) =>
      prev.map((m, i) =>
        i === index ? { ...m, hasDraft: false, draftContent: undefined } : m
      )
    );
    if (editingDraftIndex === index) {
      setEditingDraftIndex(null);
      setEditingDraftContent("");
    }
  };

  /**
   * Enter inline edit mode for a draft so the user can tweak it
   * before inserting into the slide.
   */
  const startEditDraft = (index: number, content: string) => {
    setEditingDraftIndex(index);
    setEditingDraftContent(content);
  };

  /**
   * Persist edits back to the message and exit edit mode.
   */
  const saveEditDraft = (index: number) => {
    setMessages((prev) =>
      prev.map((m, i) =>
        i === index ? { ...m, draftContent: editingDraftContent } : m
      )
    );
    setEditingDraftIndex(null);
    setEditingDraftContent("");
  };

  /** Cancel inline edit without saving. */
  const cancelEditDraft = () => {
    setEditingDraftIndex(null);
    setEditingDraftContent("");
  };

  // Parse file on load, then analyze current slide
  useEffect(() => {
    const init = async () => {
      // Parse the full PPTX for table content
      const slides = await parseFullFile();

      // Get current slide and analyze
      const slideIndex = await getCurrentSlideIndex();
      const text = slides[slideIndex] || (await getActiveSlideText());
      if (text) {
        setSlideText(text);
        await analyzeSlide(text);
      }
    };
    init();

    // Re-analyze when user navigates to a different slide
    const cleanup = onSlideSelectionChanged(async () => {
      const text = await readSlide();
      if (text) {
        await analyzeSlide(text);
      }
    });
    return cleanup;
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  /**
   * Handle confirming a candidate step from the ambiguity UI.
   */
  const confirmStep = (step: string) => {
    const match = ALL_STEPS.find((s) => s.key === step);
    if (match) {
      setStepOverride(step);
      setDetection({ step, label: match.label, confidence: 1.0 });
      setShowCandidates(false);
    }
  };

  /**
   * Handle selecting a step from the override dropdown.
   */
  const handleStepOverride = (_: unknown, data: { optionValue?: string }) => {
    const step = data.optionValue;
    if (step) {
      const match = ALL_STEPS.find((s) => s.key === step);
      setStepOverride(step);
      if (match) {
        setDetection({ step, label: match.label, confidence: 1.0 });
      }
    }
  };

  /**
   * Handle selecting a persona from the override dropdown.
   * Value "auto" clears the override and lets the backend pick by step.
   */
  const handlePersonaOverride = (_: unknown, data: { optionValue?: string }) => {
    const value = data.optionValue;
    if (!value || value === "auto") {
      setPersonaOverride(null);
    } else {
      setPersonaOverride(value);
    }
  };

  // Determine the effective step (override takes priority)
  const effectiveStep = stepOverride || detection?.step || "UNKNOWN";
  const effectiveLabel = stepOverride
    ? ALL_STEPS.find((s) => s.key === stepOverride)?.label || ""
    : detection?.label || "Unknown";

  return (
    <FluentProvider theme={webLightTheme}>
      <div style={{ padding: "12px", height: "100vh", display: "flex", flexDirection: "column" }}>
        {/* Header */}
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <Text size={500} weight="bold">
            🤖 8D Assistant
          </Text>
          <Button
            size="small"
            appearance="subtle"
            icon={showNavigator ? <ChevronUpRegular /> : <ChevronDownRegular />}
            onClick={() => setShowNavigator(!showNavigator)}
          >
            Progress
          </Button>
        </div>

        {/* Step Navigator (Screen 5) — collapsible */}
        {showNavigator && (
          <div className="step-navigator">
            {ALL_STEPS.map((s) => {
              const isCurrent = s.key === effectiveStep;
              const stepNum = parseInt(s.key.slice(1), 10);
              const currentNum = effectiveStep !== "UNKNOWN" ? parseInt(effectiveStep.slice(1), 10) : -1;
              const isComplete = currentNum >= 0 && stepNum < currentNum;
              return (
                <div
                  key={s.key}
                  className={`step-navigator__item ${isCurrent ? "step-navigator__item--current" : ""} ${isComplete ? "step-navigator__item--complete" : ""}`}
                  onClick={() => confirmStep(s.key)}
                >
                  <span className="step-navigator__icon">
                    {isComplete ? "✅" : isCurrent ? "▶" : "○"}
                  </span>
                  <Text size={200}>
                    {s.key} · {s.label}
                  </Text>
                </div>
              );
            })}
          </div>
        )}

        {/* Slide Context Status */}
        <div style={{ marginTop: 8, padding: 8, background: "#f0f0f0", borderRadius: 4 }}>
          {slideLoading ? (
            <Spinner size="tiny" label="Reading slide..." />
          ) : slideText ? (
            <>
              <Text size={200}>
                📄 Slide content loaded ({slideText.length} chars)
                {fileParsed && " · Full deck parsed"}
              </Text>
              {slideText.length < 50 && fileParsed && (
                <Text size={200} style={{ display: "block", marginTop: 4, color: "#a16207" }}>
                  ⚠ This slide may contain images or embedded objects — text extraction is limited.
                </Text>
              )}
            </>
          ) : (
            <Text size={200}>📄 No slide text detected — add content to slides to enable step detection</Text>
          )}
        </div>

        {/* Ambiguity Resolution (Screen 6) */}
        {showCandidates && candidates.length > 0 && (
          <div className="ambiguity-panel">
            <Text size={300} weight="semibold">
              ⚠ Which 8D step is this slide?
            </Text>
            <Text size={200} style={{ display: "block", marginTop: 4, color: "#555" }}>
              Auto-detection wasn't certain. Please select the correct step:
            </Text>
            <div style={{ marginTop: 8 }}>
              {candidates.map((c) => (
                <div
                  key={c.step}
                  className={`ambiguity-option ${selectedCandidate === c.step ? "ambiguity-option--selected" : ""}`}
                  onClick={() => setSelectedCandidate(c.step)}
                >
                  <span className="ambiguity-option__radio">
                    {selectedCandidate === c.step ? "●" : "○"}
                  </span>
                  <Text size={200}>
                    {c.step} · {c.label}
                  </Text>
                </div>
              ))}
              {/* Always show "Other" option to let user pick any step */}
              <Dropdown
                placeholder="Other step..."
                size="small"
                style={{ marginTop: 6, width: "100%" }}
                onOptionSelect={(_ev, data) => {
                  if (data.optionValue) setSelectedCandidate(data.optionValue);
                }}
              >
                {ALL_STEPS.map((s) => (
                  <Option key={s.key} value={s.key} text={`${s.key} · ${s.label}`}>{s.key} · {s.label}</Option>
                ))}
              </Dropdown>
            </div>
            <Button
              appearance="primary"
              size="small"
              style={{ marginTop: 8 }}
              disabled={!selectedCandidate}
              onClick={() => selectedCandidate && confirmStep(selectedCandidate)}
            >
              Confirm Step
            </Button>
          </div>
        )}

        {/* Step Detection (with override dropdown) */}
        {detection && !showCandidates && (
          <div style={{ marginTop: 12 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Text size={300} weight="semibold">
                {effectiveStep} · {effectiveLabel}
              </Text>
              {stepOverride && (
                <Badge appearance="outline" color="informative" style={{ fontSize: 10 }}>
                  Override
                </Badge>
              )}
            </div>
            <Dropdown
              placeholder="Change step..."
              size="small"
              style={{ marginTop: 4, width: "100%" }}
              value={stepOverride || undefined}
              onOptionSelect={handleStepOverride}
            >
              {ALL_STEPS.map((s) => (
                <Option key={s.key} value={s.key} text={`${s.key} · ${s.label}`}>{s.key} · {s.label}</Option>
              ))}
            </Dropdown>

            {/* Persona override (FR-002) */}
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8 }}>
              <Text size={200} weight="semibold">
                AI Persona
              </Text>
              {activePersona && (
                <Badge
                  appearance="outline"
                  color={activePersona.source === "override" ? "informative" : "subtle"}
                  style={{ fontSize: 10 }}
                >
                  {activePersona.label} ({activePersona.source})
                </Badge>
              )}
            </div>
            <Dropdown
              placeholder="Auto (by step)"
              size="small"
              style={{ marginTop: 4, width: "100%" }}
              value={
                personaOverride
                  ? PERSONAS.find((p) => p.key === personaOverride)?.label || ""
                  : "Auto (by step)"
              }
              selectedOptions={personaOverride ? [personaOverride] : ["auto"]}
              onOptionSelect={handlePersonaOverride}
            >
              <Option key="auto" value="auto" text="Auto (by step)">Auto (by step)</Option>
              {PERSONAS.map((p) => (
                <Option key={p.key} value={p.key} text={p.label}>{p.label}</Option>
              ))}
            </Dropdown>

            <ProgressBar
              value={completeness}
              style={{ marginTop: 6 }}
            />
            <Text size={200}>
              {Math.round(completeness * 100)}% complete
            </Text>
          </div>
        )}

        {/* Conversation */}
        <div className="chat-messages" style={{ flex: 1, overflowY: "auto", marginTop: 12 }}>
          {messages.map((msg, i) => (
            <div
              key={i}
              className={msg.role === "user" ? "chat-message chat-message--user" : "chat-message chat-message--assistant"}
            >
              <Text size={200} weight="semibold">
                {msg.role === "user" ? "🧑 You:" : "🤖 Assistant:"}
              </Text>
              {msg.role === "assistant" && msg.persona && (
                <Badge
                  appearance="outline"
                  color={msg.persona.source === "override" ? "informative" : "subtle"}
                  style={{ fontSize: 10, marginLeft: 6 }}
                >
                  {msg.persona.label}
                </Badge>
              )}
              {msg.role === "user" ? (
                <Text size={300} style={{ display: "block", marginTop: 2 }}>
                  {msg.content}
                </Text>
              ) : (
                <div className="markdown-body">
                  <ReactMarkdown>{msg.content}</ReactMarkdown>
                </div>
              )}
              {msg.hasDraft && msg.draftContent && (
                <div style={{ marginTop: 8, padding: 8, background: "#fff3cd", borderRadius: 4 }}>
                  <Badge appearance="outline">⚠ AI-suggested</Badge>
                  {editingDraftIndex === i ? (
                    <>
                      <Textarea
                        value={editingDraftContent}
                        onChange={(_, data) => setEditingDraftContent(data.value)}
                        style={{ marginTop: 4, width: "100%" }}
                        rows={4}
                      />
                      <div style={{ marginTop: 8 }}>
                        <Button
                          appearance="primary"
                          size="small"
                          onClick={() => saveEditDraft(i)}
                          disabled={!editingDraftContent.trim()}
                        >
                          💾 Save
                        </Button>
                        <Button size="small" style={{ marginLeft: 4 }} onClick={cancelEditDraft}>
                          ✖ Cancel
                        </Button>
                      </div>
                    </>
                  ) : (
                    <>
                      <Text size={300} style={{ display: "block", marginTop: 4 }}>
                        {msg.draftContent}
                      </Text>
                      <div style={{ marginTop: 8 }}>
                        <Button appearance="primary" size="small" onClick={() => insertDraft(msg.draftContent!)}>
                          ✅ Insert
                        </Button>
                        <Button
                          size="small"
                          style={{ marginLeft: 4 }}
                          onClick={() => startEditDraft(i, msg.draftContent!)}
                        >
                          ✏ Edit
                        </Button>
                        <Button
                          size="small"
                          style={{ marginLeft: 4 }}
                          onClick={() => discardDraft(i)}
                        >
                          🗑 Discard
                        </Button>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
          {loading && <Spinner size="small" label="Agent thinking..." />}
          <div ref={messagesEndRef} />
        </div>

        {/* Chat Input */}
        <div style={{ display: "flex", gap: 4, marginTop: 8 }}>
          <Textarea
            value={input}
            onChange={(_, data) => setInput(data.value)}
            placeholder="Type your response..."
            style={{ flex: 1 }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
              }
            }}
          />
          <Button
            icon={<SendRegular />}
            appearance="primary"
            onClick={sendMessage}
            disabled={loading || !input.trim()}
          />
        </div>
      </div>
    </FluentProvider>
  );
};

export default App;
