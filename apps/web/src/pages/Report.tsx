// Report & Ask (D6/D7, master §12.8): primary action "Submit report"; Ask is secondary on this screen.
import { useEffect, useRef, useState, type ChangeEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Camera, Mic, Square, Volume2 } from 'lucide-react';
import { PageTransition } from '@/design/components/PageTransition';
import { Button } from '@/design/ui/button';
import { Card, CardTitle } from '@/design/ui/card';
import { ErrorState } from '@/design/components/StateViews';
import { api, askAssistant } from '@/lib/api/endpoints';
import { usePrefs } from '@/lib/prefs/store';
import { WARDS } from '@/mocks/data/wards';
import { compressPhoto } from '@/lib/report/compressPhoto';
import { getCurrentPosition } from '@/lib/report/location';
import { useSpeechRecognition } from '@/lib/voice/useSpeechRecognition';
import { speak, speechSynthesisSupported, stopSpeaking } from '@/lib/voice/speak';
import type { CitizenReport, Lang } from '@/contract/types';
import { cn } from '@/lib/utils';

const KINDS: CitizenReport['kind'][] = ['burning', 'dust', 'smoke', 'other'];

export default function Report() {
  const { t, i18n } = useTranslation();
  const prefs = usePrefs();
  const lang = (i18n.language as Lang) || 'en';
  const ward = WARDS.find((w) => w.id === prefs.ward_id) ?? WARDS[0];

  const [kind, setKind] = useState<CitizenReport['kind']>('smoke');
  // The landing's "Smell smoke? Tell us where" box hands its text over as ?text=.
  const [params] = useSearchParams();
  const [text, setText] = useState(() => params.get('text') ?? '');
  const [consent, setConsent] = useState(false);
  const [reportId, setReportId] = useState<string | null>(null);
  const [photoUrl, setPhotoUrl] = useState<string | null>(null);
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [compressing, setCompressing] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Auto location (D6): try the device's real position first, fall back to the saved ward's centroid.
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [locating, setLocating] = useState(true);
  const [locatedFromDevice, setLocatedFromDevice] = useState(false);
  useEffect(() => {
    let cancelled = false;
    getCurrentPosition().then((pos) => {
      if (cancelled) return;
      if (pos) {
        setCoords(pos);
        setLocatedFromDevice(true);
      } else {
        setCoords({ lat: ward.centroid[1], lng: ward.centroid[0] });
      }
      setLocating(false);
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- re-run only if the ward fallback changes
  }, [ward.id]);

  const textVoice = useSpeechRecognition(lang);

  async function onPhotoSelected(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setCompressing(true);
    try {
      const compressed = await compressPhoto(file);
      setPhotoFile(compressed);
      setPhotoUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return URL.createObjectURL(compressed);
      });
    } finally {
      setCompressing(false);
    }
  }

  const submit = useMutation({
    mutationFn: () =>
      api.createReport({
        kind,
        lat: coords?.lat ?? ward.centroid[1],
        lng: coords?.lng ?? ward.centroid[0],
        text: text || undefined,
        lang,
        consent,
        photo: photoFile ?? undefined,
      }),
    onSuccess: (r) => setReportId(r.id),
  });

  const status = useQuery({
    queryKey: ['vn', 'reports', reportId],
    queryFn: () => api.reports([reportId!]),
    enabled: !!reportId,
    refetchInterval: (q) => (q.state.data?.[0]?.status === 'linked' ? false : 1500),
  });
  const currentReport = status.data?.[0];

  return (
    <PageTransition>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-6 py-8">
        <h1 className="font-display text-[28px] leading-[34px] font-semibold">{t('report.title')}</h1>

        <Card className="flex flex-col gap-4">
          <div className="grid grid-cols-4 gap-2" role="radiogroup" aria-label="Report kind">
            {KINDS.map((k) => (
              <button
                key={k}
                type="button"
                role="radio"
                aria-checked={kind === k}
                onClick={() => setKind(k)}
                className={cn('touch-target rounded-[10px] border px-2 py-3 text-xs font-medium', kind === k ? 'border-accent bg-accent/10' : 'border-line bg-surface')}
              >
                {t(`report.kind_${k}`)}
              </button>
            ))}
          </div>

          <input ref={fileInputRef} type="file" accept="image/*" capture="environment" onChange={onPhotoSelected} className="hidden" data-testid="photo-input" />
          {photoUrl ? (
            <div className="flex flex-col gap-2">
              <img src={photoUrl} alt="" className="h-40 w-full rounded-[10px] object-cover" />
              <Button variant="outline" size="sm" onClick={() => fileInputRef.current?.click()} className="self-start">
                <Camera className="size-4" aria-hidden />
                {t('report.retake_photo')}
              </Button>
            </div>
          ) : (
            <Button variant="outline" onClick={() => fileInputRef.current?.click()} disabled={compressing} className="self-start" data-testid="take-photo">
              <Camera className="size-4" aria-hidden />
              {compressing ? t('report.compressing_photo') : t('report.take_photo')}
            </Button>
          )}

          <p className="text-text-2 text-xs" data-testid="location-status">
            {locating ? t('report.locating') : locatedFromDevice ? t('report.location_found') : t('report.location_ward_fallback')}
          </p>

          <div className="relative">
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={t('report.describe_placeholder')}
              className="border-line min-h-20 w-full rounded-[10px] border bg-transparent p-3 pr-12 text-sm"
            />
            {textVoice.supported && (
              <button
                type="button"
                onClick={() => (textVoice.listening ? textVoice.stop() : textVoice.start((t) => setText((prev) => (prev ? `${prev} ${t}` : t))))}
                aria-label={t('report.speak_instead')}
                aria-pressed={textVoice.listening}
                data-testid="report-voice-input"
                className={cn('touch-target absolute top-2 right-2 grid place-items-center rounded-[6px]', textVoice.listening ? 'bg-accent text-primary-foreground' : 'bg-surface-2 text-text-2')}
              >
                <Mic className="size-4" aria-hidden />
              </button>
            )}
          </div>
          {textVoice.listening && (
            <p className="text-accent text-xs" role="status">
              {t('report.listening')}
            </p>
          )}

          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="size-4" />
            {t('report.consent')}
          </label>
          <Button size="lg" disabled={!consent || submit.isPending} onClick={() => submit.mutate()} data-testid="submit-report">
            {t('report.submit')}
          </Button>

          {submit.isError && <ErrorState error={submit.error} onRetry={() => submit.mutate()} compact />}
          {status.isError && <ErrorState error={status.error} onRetry={() => status.refetch()} compact />}
          {currentReport && (
            <p className="text-text-2 text-sm" data-testid="report-status">
              {t(`report.status_${currentReport.status === 'received' ? 'received' : currentReport.status === 'checked' ? 'checked' : 'linked'}`)}
            </p>
          )}
        </Card>

        <AskAssistant lang={lang} wardId={ward.id} />
      </main>
    </PageTransition>
  );
}

function AskAssistant({ lang, wardId }: { lang: Lang; wardId: string }) {
  const { t } = useTranslation();
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [citations, setCitations] = useState<{ title: string; url: string }[]>([]);
  const [asking, setAsking] = useState(false);
  const [reading, setReading] = useState(false);
  const [askError, setAskError] = useState<unknown>(null);
  const abortRef = useRef<AbortController | null>(null);
  const voice = useSpeechRecognition(lang);

  useEffect(
    () => () => {
      abortRef.current?.abort();
      stopSpeaking();
    },
    [],
  );

  async function ask(q: string) {
    if (!q.trim()) return;
    setAnswer('');
    setCitations([]);
    setAskError(null);
    setAsking(true);
    abortRef.current = new AbortController();
    try {
      for await (const chunk of askAssistant(q, lang, wardId, abortRef.current.signal)) {
        if (chunk.delta) setAnswer((a) => a + chunk.delta);
        if (chunk.citations) setCitations(chunk.citations);
      }
    } catch (e) {
      if ((e as Error)?.name !== 'AbortError') setAskError(e);
    } finally {
      setAsking(false);
    }
  }

  function toggleReadAloud() {
    if (reading) {
      stopSpeaking();
      setReading(false);
      return;
    }
    if (speak(answer, lang)) setReading(true);
  }

  return (
    <Card className="flex flex-col gap-3">
      <CardTitle as="h2">{t('report.ask_placeholder')}</CardTitle>
      <input
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        placeholder={t('report.ask_placeholder')}
        className="border-line w-full rounded-[6px] border bg-transparent px-3 py-2 text-sm"
        onKeyDown={(e) => e.key === 'Enter' && ask(question)}
      />
      <div className="flex items-center gap-2">
        {voice.supported && (
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-pressed={voice.listening}
            aria-label={t('report.ask_voice')}
            onClick={() =>
              voice.listening
                ? voice.stop()
                : voice.start((text) => {
                    setQuestion(text);
                    ask(text);
                  })
            }
            data-testid="ask-voice"
          >
            <Mic className={cn('size-4', voice.listening && 'text-accent')} aria-hidden />
          </Button>
        )}
        {voice.listening && (
          <p className="text-accent text-xs" role="status">
            {t('report.listening')}
          </p>
        )}
        <Button onClick={() => ask(question)} disabled={asking} className="ml-auto" data-testid="ask-submit">
          {t('report.ask_ask')}
        </Button>
      </div>
      {askError != null && <ErrorState error={askError} onRetry={() => ask(question)} compact />}
      {answer && (
        <div className="text-sm" data-testid="ask-answer" lang={lang}>
          <p>{answer}</p>
          {citations.length > 0 && (
            <ul className="text-text-2 mt-2 list-inside list-disc text-xs">
              {citations.map((c) => (
                <li key={c.url + c.title}>{c.title}</li>
              ))}
            </ul>
          )}
          {speechSynthesisSupported && !asking && (
            <Button variant="outline" size="sm" className="mt-2" onClick={toggleReadAloud} data-testid="read-aloud">
              {reading ? <Square className="size-4" aria-hidden /> : <Volume2 className="size-4" aria-hidden />}
              {reading ? t('report.stop_reading') : t('report.read_aloud')}
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}
