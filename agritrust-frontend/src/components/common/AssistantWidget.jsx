import { useState } from 'react';
import { MessageCircle, X, Send, Volume2, Mic } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { assistantService } from '../../services/assistantService';

const QUICK_PROMPTS = {
  en: ['Best Tomato market price?', 'Check Onion price & profit', 'ML quality grading status'],
  kn: ['ಟೊಮೆಟೊ ಉತ್ತಮ ಮಾರುಕಟ್ಟೆ ಬೆಲೆ?', 'ಈರುಳ್ಳಿ ಬೆಲೆ ಮತ್ತು ಲಾಭ', 'ML ಗುಣಮಟ್ಟ ಮಾದರಿ ಸ್ಥಿತಿ'],
  hi: ['टमाटर का बेस्ट मंडी भाव?', 'प्याज का भाव और मुनाफा', 'ML गुणवत्ता मॉडल स्थिति'],
};

const LANG_OPTIONS = [
  { code: 'en', label: 'English' },
  { code: 'kn', label: 'ಕನ್ನಡ' },
  { code: 'hi', label: 'हिन्दी' },
];

export default function AssistantWidget() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [language, setLanguage] = useState('en');
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceNotice, setVoiceNotice] = useState('');
  const [messages, setMessages] = useState([]);

  if (!user) return null;

  const sendQuestion = async (textToSend) => {
    const q = (textToSend ?? question).trim();
    if (!q || loading) return;

    setMessages((prev) => [...prev, { role: 'user', text: q, language }]);
    setQuestion('');
    setLoading(true);
    try {
      const res = await assistantService.chat({
        question: q,
        language,
        quantityKg: 500,
      });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res.answer,
          intent: res.intent,
          speechLocale: res.speechLocale || 'en-IN',
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: err?.response?.data?.detail || 'Assistant service unavailable right now.',
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const speakText = (text, locale) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = locale || 'en-IN';
    window.speechSynthesis.speak(utter);
  };

  const handleVoiceInput = () => {
    setVoiceNotice('');
    const SpeechRec = typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition);
    if (!SpeechRec) {
      setVoiceNotice('Voice recognition is not supported in this browser. Please type your question below.');
      return;
    }
    try {
      const recognition = new SpeechRec();
      recognition.lang = language === 'kn' ? 'kn-IN' : language === 'hi' ? 'hi-IN' : 'en-IN';
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;
      recognition.onstart = () => setListening(true);
      recognition.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript || '';
        if (transcript) {
          setQuestion(transcript);
          sendQuestion(transcript);
        }
      };
      recognition.onerror = (event) => {
        setListening(false);
        if (event?.error === 'not-allowed' || event?.error === 'service-not-allowed') {
          setVoiceNotice('Microphone permission denied. Allow mic access or type your question below.');
        } else {
          setVoiceNotice(`Voice input unavailable (${event?.error || 'error'}). Please type your question.`);
        }
      };
      recognition.onend = () => setListening(false);
      recognition.start();
    } catch {
      setListening(false);
      setVoiceNotice('Unable to start microphone. Please type your question.');
    }
  };

  const hasSpeechRec = typeof window !== 'undefined' && Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);

  return (
    <div style={{ position: 'fixed', bottom: 20, right: 20, zIndex: 999 }}>
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open AgriTrust AI Assistant"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            padding: '11px 16px',
            borderRadius: 999,
            border: 'none',
            background: '#166534',
            color: '#fff',
            fontWeight: 600,
            fontSize: 13,
            boxShadow: '0 8px 24px rgba(22, 101, 52, 0.35)',
            cursor: 'pointer',
          }}
        >
          <MessageCircle size={18} />
          AI Assistant (EN / ಕನ್ನಡ / हिन्दी)
        </button>
      ) : (
        <div
          style={{
            width: 350,
            maxWidth: 'calc(100vw - 32px)',
            background: '#fff',
            borderRadius: 14,
            border: '1px solid #d1d5db',
            boxShadow: '0 16px 36px rgba(15, 23, 42, 0.22)',
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              background: '#166534',
              color: '#fff',
              padding: '10px 14px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
            }}
          >
            <div>
              <div style={{ fontWeight: 700, fontSize: 14 }}>AgriTrust AI Assistant</div>
              <div style={{ fontSize: 11, opacity: 0.9 }}>Real DB, Market & Traceability Data</div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close Assistant"
              style={{ background: 'transparent', border: 'none', color: '#fff', cursor: 'pointer' }}
            >
              <X size={18} />
            </button>
          </div>

          <div style={{ display: 'flex', gap: 6, padding: '8px 12px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
            {LANG_OPTIONS.map((opt) => (
              <button
                key={opt.code}
                type="button"
                onClick={() => setLanguage(opt.code)}
                style={{
                  flex: 1,
                  padding: '5px 8px',
                  fontSize: 12,
                  fontWeight: 600,
                  borderRadius: 6,
                  border: language === opt.code ? '1px solid #166534' : '1px solid #cbd5e1',
                  background: language === opt.code ? '#dcfce7' : '#fff',
                  color: language === opt.code ? '#166534' : '#334155',
                  cursor: 'pointer',
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div style={{ padding: 12, height: 240, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8, background: '#ffffff' }}>
            {messages.length === 0 && (
              <div style={{ fontSize: 12, color: '#475569' }}>
                <div style={{ marginBottom: 8 }}>Try asking:</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {(QUICK_PROMPTS[language] || QUICK_PROMPTS.en).map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => sendQuestion(prompt)}
                      style={{
                        textAlign: 'left',
                        fontSize: 12,
                        padding: '6px 10px',
                        borderRadius: 8,
                        border: '1px solid #e2e8f0',
                        background: '#f8fafc',
                        color: '#1e293b',
                        cursor: 'pointer',
                      }}
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, idx) => (
              <div
                key={idx}
                style={{
                  alignSelf: m.role === 'user' ? 'flex-end' : 'flex-start',
                  maxWidth: '88%',
                  padding: '8px 10px',
                  borderRadius: 10,
                  fontSize: 12.5,
                  lineHeight: 1.45,
                  background: m.role === 'user' ? '#166534' : '#f1f5f9',
                  color: m.role === 'user' ? '#fff' : '#0f172a',
                }}
              >
                <div>{m.text}</div>
                {m.role === 'assistant' && typeof window !== 'undefined' && 'speechSynthesis' in window && (
                  <button
                    type="button"
                    onClick={() => speakText(m.text, m.speechLocale)}
                    title="Read aloud"
                    style={{
                      marginTop: 4,
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 4,
                      fontSize: 11,
                      color: '#166534',
                      background: 'transparent',
                      border: 'none',
                      padding: 0,
                      cursor: 'pointer',
                    }}
                  >
                    <Volume2 size={12} /> Listen
                  </button>
                )}
              </div>
            ))}
            {loading && <div style={{ fontSize: 12, color: '#64748b' }}>Checking live data...</div>}
            {listening && <div style={{ fontSize: 12, color: '#166534', fontWeight: 600 }}>Listening ({language.toUpperCase()})...</div>}
            {voiceNotice && <div style={{ fontSize: 11.5, color: '#b45309', background: '#fef3c7', padding: '6px 8px', borderRadius: 6 }}>{voiceNotice}</div>}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion();
            }}
            style={{ display: 'flex', gap: 6, padding: 10, borderTop: '1px solid #e2e8f0', background: '#f8fafc' }}
          >
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={
                language === 'kn'
                  ? 'ಪ್ರಶ್ನೆ ಕೇಳಿ...'
                  : language === 'hi'
                    ? 'अपना प्रश्न पूछें...'
                    : 'Ask price, batch AT-..., delivery...'
              }
              style={{
                flex: 1,
                fontSize: 12.5,
                padding: '7px 10px',
                borderRadius: 8,
                border: '1px solid #cbd5e1',
                outline: 'none',
              }}
            />
            {hasSpeechRec && (
              <button
                type="button"
                onClick={handleVoiceInput}
                title="Voice input"
                style={{
                  padding: '0 8px',
                  borderRadius: 8,
                  border: '1px solid #cbd5e1',
                  background: '#fff',
                  color: '#334155',
                  cursor: 'pointer',
                }}
              >
                <Mic size={15} />
              </button>
            )}
            <button
              type="submit"
              disabled={loading || !question.trim()}
              style={{
                padding: '0 10px',
                borderRadius: 8,
                border: 'none',
                background: '#166534',
                color: '#fff',
                cursor: 'pointer',
                opacity: loading || !question.trim() ? 0.6 : 1,
              }}
            >
              <Send size={15} />
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
