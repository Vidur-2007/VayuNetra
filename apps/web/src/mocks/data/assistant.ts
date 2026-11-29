// Assistant SSE answer with citations — mock stand-in for POST /api/assistant/ask (master §8.2).
// Live mode reads a real SSE stream; mock mode yields the same shape from an async generator.
export interface AssistantChunk {
  delta?: string;
  done?: boolean;
  citations?: { title: string; url: string }[];
  tools_used?: string[];
}

const ANSWERS: Record<'en' | 'hi' | 'te', { text: string; citations: { title: string; url: string }[] }> = {
  en: {
    text: 'Today, PM2.5 in your ward is in the Moderate band. The leading hypothesis is biomass and firecracker burning overnight, evidence-weighted 55-70%. It is safe for most people to be outside briefly; sensitive groups should limit time outdoors between 6am and 9am.',
    citations: [
      { title: 'CPCB National Air Quality Index', url: 'https://cpcb.nic.in/national-air-quality-index/' },
      { title: "VayuNetra forecast model v1 — today's episode note", url: '#' },
    ],
  },
  hi: {
    text: 'आज आपके वार्ड में PM2.5 "मध्यम" श्रेणी में है। प्रमुख परिकल्पना रात भर बायोमास और पटाखों के जलने की है, जिसका प्रमाण-भारित हिस्सा 55-70% है। अधिकांश लोगों के लिए थोड़ी देर बाहर रहना सुरक्षित है; संवेदनशील समूहों को सुबह 6 से 9 बजे के बीच बाहर कम समय बिताना चाहिए।',
    citations: [
      { title: 'सीपीसीबी राष्ट्रीय वायु गुणवत्ता सूचकांक', url: 'https://cpcb.nic.in/national-air-quality-index/' },
      { title: 'वायुनेत्र फोरकास्ट मॉडल v1 — आज का एपिसोड नोट', url: '#' },
    ],
  },
  te: {
    text: 'ఈ రోజు మీ వార్డులో PM2.5 "మధ్యస్థం" శ్రేణిలో ఉంది. రాత్రంతా బయోమాస్ మరియు టపాసులు కాల్చడమే ప్రధాన పరికల్పన, సాక్ష్యం-భారిత వాటా 55-70%. చాలా మందికి కొద్దిసేపు బయట ఉండటం సురక్షితం; సున్నితమైన వర్గాలు ఉదయం 6 నుండి 9 గంటల మధ్య బయట సమయం తగ్గించాలి.',
    citations: [
      { title: 'CPCB జాతీయ వాయు నాణ్యత సూచిక', url: 'https://cpcb.nic.in/national-air-quality-index/' },
      { title: 'వాయునేత్ర ఫోర్‌కాస్ట్ మోడల్ v1 — నేటి ఎపిసోడ్ నోట్', url: '#' },
    ],
  },
};

export async function* streamAssistantAnswer(lang: 'en' | 'hi' | 'te'): AsyncGenerator<AssistantChunk> {
  const { text, citations } = ANSWERS[lang] ?? ANSWERS.en;
  const words = text.split(' ');
  for (let i = 0; i < words.length; i += 3) {
    await new Promise((r) => setTimeout(r, 60));
    yield { delta: words.slice(i, i + 3).join(' ') + ' ' };
  }
  yield { done: true, citations, tools_used: ['forecast', 'evidence'] };
}
