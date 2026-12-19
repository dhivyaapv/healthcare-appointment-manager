import { useState } from "react";
import styled from "styled-components";
import api from "../api";

export const URGENCY_COLORS = {
  Emergency: { bg: "#fef2f2", fg: "#b91c1c", bd: "#fecaca" },
  High: { bg: "#fff7ed", fg: "#c2410c", bd: "#fed7aa" },
  Medium: { bg: "#fffbeb", fg: "#b45309", bd: "#fde68a" },
  Low: { bg: "#f0fdf4", fg: "#166534", bd: "#bbf7d0" },
};

export function parseSummary(raw) {
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null; // legacy plain-text summaries
  }
}

export function UrgencyBadge({ level }) {
  if (!level) return null;
  const c = URGENCY_COLORS[level] || URGENCY_COLORS.Medium;
  return (
    <Badge style={{ background: c.bg, color: c.fg, borderColor: c.bd }}>
      {level.toUpperCase()}
    </Badge>
  );
}

/** Live AI symptom check shown inside the booking form. */
export default function AiTriage({ symptoms, onSuggestSpecialty }) {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const analyse = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.post("/ai/triage", { symptoms });
      setResult(res.data);
    } catch (err) {
      setResult(null);
      setError(
        err.response?.status === 429
          ? "Too many requests — please wait a minute and try again."
          : "AI check is unavailable right now. You can still book your appointment."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <Wrap>
      <CheckBtn
        type="button"
        onClick={analyse}
        disabled={loading || symptoms.trim().length < 3}
      >
        {loading ? "Analysing…" : "🤖 Check my symptoms with AI"}
      </CheckBtn>

      {error && <Note className="error">{error}</Note>}

      {result?.emergency_message && (
        <Emergency role="alert">🚨 {result.emergency_message}</Emergency>
      )}

      {result && (
        <Card>
          <Row>
            <strong>{result.chief_complaint}</strong>
            <UrgencyBadge level={result.urgency_level} />
          </Row>

          {result.needs_manual_review && (
            <Note>AI was unavailable, so your doctor will review your symptoms manually.</Note>
          )}

          {result.recommended_specialty && (
            <p>
              Suggested department: <b>{result.recommended_specialty}</b>{" "}
              <LinkBtn type="button" onClick={() => onSuggestSpecialty(result.recommended_specialty)}>
                Use this
              </LinkBtn>
            </p>
          )}

          {result.red_flags?.length > 0 && (
            <p>⚠️ Warning signs noticed: {result.red_flags.join(", ")}</p>
          )}

          <Disclaimer>{result.disclaimer}</Disclaimer>
        </Card>
      )}
    </Wrap>
  );
}

const Wrap = styled.div`margin-top: 12px; display: flex; flex-direction: column; gap: 12px;`;
const CheckBtn = styled.button`
  align-self: flex-start; padding: 9px 16px; border-radius: 8px; cursor: pointer;
  border: 1px solid #0284c7; background: #f0f9ff; color: #0369a1; font-weight: 600; font-size: 0.85rem;
  &:disabled { opacity: 0.5; cursor: not-allowed; }
`;
const Card = styled.div`
  border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; background: #f8fafc;
  font-size: 0.88rem; color: #334155; p { margin: 8px 0 0; }
`;
const Row = styled.div`display: flex; justify-content: space-between; align-items: center; gap: 12px;`;
const Badge = styled.span`
  padding: 4px 10px; border-radius: 20px; font-size: 0.7rem; font-weight: 700; border: 1px solid; letter-spacing: 0.5px;
`;
const Emergency = styled.div`
  background: #fef2f2; color: #991b1b; border: 2px solid #ef4444; border-radius: 10px;
  padding: 14px 16px; font-weight: 600; font-size: 0.92rem;
`;
const Note = styled.div`font-size: 0.82rem; color: #92400e; &.error { color: #dc2626; }`;
const LinkBtn = styled.button`
  background: none; border: none; color: #0284c7; font-weight: 700; cursor: pointer; padding: 0; text-decoration: underline;
`;
const Disclaimer = styled.small`display: block; margin-top: 10px; color: #64748b;`;
