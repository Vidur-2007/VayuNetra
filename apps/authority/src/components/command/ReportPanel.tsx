// The reporter's output (C6): action plan with regulation citations and the three citizen alerts (en/hi/te).
import type { Report } from '@/contract/types';
import { Markdown } from '@/lib/markdown';

const LANG = { en: 'English', hi: 'Hindi', te: 'Telugu' } as const;

export function ReportPanel({ report }: { report: Report }) {
  return (
    <section aria-labelledby="report-title" className="bg-surface mt-4 rounded-[18px] p-4" data-testid="report-panel">
      <h2 id="report-title" className="text-[20px] leading-7 font-semibold">
        Action plan and alerts
      </h2>
      <p className="text-ai mt-1 text-[12px]">Drafted by the reporter agent from verified evidence · every number comes from the engines</p>
      <div className="mt-3 grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,360px)]">
        <div className="grid content-start gap-3">
          <Markdown source={report.markdown} className="grid gap-2 text-[14px] leading-6" />
          {report.citations.length > 0 && (
            <section aria-label="Citations">
              <h3 className="text-[13px] font-medium">Basis</h3>
              <ol className="text-text-2 mt-1 grid gap-1 text-[13px]" data-testid="citations">
                {report.citations.map((c, i) => (
                  <li key={c.url}>
                    <span className="tabular mr-1">[R{i + 1}]</span>
                    <a href={c.url} target="_blank" rel="noreferrer" className="hover:text-text underline underline-offset-2">
                      {c.title}
                    </a>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>
        <section aria-label="Citizen alerts" className="grid content-start gap-2" data-testid="report-alerts">
          <h3 className="text-[13px] font-medium">Citizen alert</h3>
          {(['en', 'hi', 'te'] as const).map((l) => (
            <div key={l} className="bg-surface-2 rounded-[10px] p-3">
              <p className="text-text-2 text-[12px]">{LANG[l]}</p>
              <p lang={l} className="text-[14px] leading-6">
                {report.alerts[l] || '—'}
              </p>
            </div>
          ))}
        </section>
      </div>
    </section>
  );
}
