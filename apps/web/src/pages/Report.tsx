// Report & Ask (D6/D7, master §12.8): primary action "Submit report"; Ask is secondary on this screen.
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery } from '@tanstack/react-query';
import { PageTransition } from '@/design/components/PageTransition';
import { Button } from '@/design/ui/button';
import { Card, CardTitle } from '@/design/ui/card';
import { api, askAssistant } from '@/lib/api/endpoints';
import { usePrefs } from '@/lib/prefs/store';
import { WARDS } from '@/mocks/data/wards';
import type { CitizenReport, Lang } from '@/contract/types';
import { cn } from '@/lib/utils';

const KINDS: CitizenReport['kind'][] = ['burning', 'dust', 'smoke', 'other'];

export default function Report() {
  const { t, i18n } = useTranslation();
  const prefs = usePrefs();
  const lang = (i18n.language as Lang) || 'en';
  const ward = WARDS.find((w) => w.id === prefs.ward_id) ?? WARDS[0];

  const [kind, setKind] = useState<CitizenReport['kind']>('smoke');
  const [text, setText] = useState('');
  const [consent, setConsent] = useState(false);
  const [reportId, setReportId] = useState<string | null>(null);

  const submit = useMutation({
    mutationFn: () => api.createReport({ kind, lat: ward.centroid[1], lng: ward.centroid[0], text: text || undefined, lang }),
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
        <h1 className="font-display text-lg font-semibold">{t('report.title')}</h1>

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
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={t('report.ask_placeholder')}
            className="border-line min-h-20 rounded-[10px] border bg-transparent p-3 text-sm"
          />
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="size-4" />
            {t('report.consent')}
          </label>
          <Button size="lg" disabled={!consent || submit.isPending} onClick={() => submit.mutate()} data-testid="submit-report">
            {t('report.submit')}
          </Button>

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
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  async function ask() {
    if (!question.trim()) return;
    setAnswer('');
    setCitations([]);
    setAsking(true);
    abortRef.current = new AbortController();
    try {
      for await (const chunk of askAssistant(question, lang, wardId, abortRef.current.signal)) {
        if (chunk.delta) setAnswer((a) => a + chunk.delta);
        if (chunk.citations) setCitations(chunk.citations);
      }
    } finally {
      setAsking(false);
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <CardTitle>{t('report.ask_placeholder')}</CardTitle>
      <div className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={t('report.ask_placeholder')}
          className="border-line flex-1 rounded-[6px] border bg-transparent px-3 py-2 text-sm"
          onKeyDown={(e) => e.key === 'Enter' && ask()}
        />
        <Button variant="outline" onClick={ask} disabled={asking} data-testid="ask-submit">
          {t('report.ask_voice')}
        </Button>
      </div>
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
        </div>
      )}
    </Card>
  );
}
