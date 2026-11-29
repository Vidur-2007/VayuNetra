// Alerts — mock, master §7.3 Alert. Includes a festival (Diwali) alert for the landing/alerts screen.
import type { Alert } from '@/contract/types';
import { WARDS } from './wards';

const hoursAgo = (h: number) => new Date(Date.now() - h * 3600_000).toISOString();

export const ALERTS: Alert[] = [
  {
    id: 'al-festival-diwali',
    audience: 'citizen',
    ward_id: 'w-charminar',
    kind: 'festival',
    severity: 'warning',
    message: {
      en: 'Diwali night: firecracker smoke expected to raise PM2.5 citywide after sunset. Keep windows shut after 8pm.',
      hi: 'दिवाली की रात: सूर्यास्त के बाद पूरे शहर में पटाखों का धुआं PM2.5 बढ़ा सकता है। रात 8 बजे के बाद खिड़कियां बंद रखें।',
      te: 'దీపావళి రాత్రి: సూర్యాస్తమయం తర్వాత నగరమంతటా టపాసుల పొగ PM2.5ని పెంచవచ్చు. రాత్రి 8 గంటల తర్వాత కిటికీలు మూసి ఉంచండి.',
    },
    created_at: hoursAgo(2),
  },
  {
    id: 'al-episode-charminar',
    audience: 'citizen',
    ward_id: 'w-charminar',
    kind: 'episode',
    severity: 'severe',
    message: {
      en: 'Charminar ward: PM2.5 is in the Very Poor band and rising. Sensitive groups should avoid outdoor activity.',
      hi: 'चारमीनार वार्ड: PM2.5 "बहुत खराब" श्रेणी में है और बढ़ रहा है। संवेदनशील समूहों को बाहरी गतिविधि से बचना चाहिए।',
      te: 'చార్మినార్ వార్డు: PM2.5 "చాలా పేలవం" శ్రేణిలో ఉంది మరియు పెరుగుతోంది. సున్నితమైన వర్గాలు బయట కార్యకలాపాలకు దూరంగా ఉండాలి.',
    },
    created_at: hoursAgo(1),
    incident_id: 'inc-diwali-2025-01',
  },
  {
    id: 'al-school-kukatpally',
    audience: 'citizen',
    ward_id: 'w-kukatpally',
    kind: 'school',
    severity: 'info',
    message: {
      en: 'Morning school-commute window (7:30-8:30am) is in the Moderate band today.',
      hi: 'आज सुबह स्कूल जाने का समय (7:30-8:30 बजे) "मध्यम" श्रेणी में है।',
      te: 'ఈ రోజు ఉదయం స్కూల్ వెళ్లే సమయం (7:30-8:30) "మధ్యస్థం" శ్రేణిలో ఉంది.',
    },
    created_at: hoursAgo(6),
  },
];

export function alertsFor(wardId?: string, audience: Alert['audience'] = 'citizen'): Alert[] {
  return ALERTS.filter((a) => a.audience === audience && (!wardId || a.ward_id === wardId));
}

export const SCHOOL_COMMUTE_ALERT = ALERTS[2];
export const FESTIVAL_ALERT = ALERTS[0];

export interface SchoolCommuteAlertConfig {
  ward_id: string;
  place_name: string;
  time: string; // 'HH:mm'
}

const SCHOOL_CONFIG_KEY = 'vn.schoolCommuteAlert';

export function readSchoolCommuteConfig(): SchoolCommuteAlertConfig | null {
  try {
    const raw = localStorage.getItem(SCHOOL_CONFIG_KEY);
    return raw ? (JSON.parse(raw) as SchoolCommuteAlertConfig) : null;
  } catch {
    return null;
  }
}

export function writeSchoolCommuteConfig(cfg: SchoolCommuteAlertConfig | null) {
  try {
    if (cfg) localStorage.setItem(SCHOOL_CONFIG_KEY, JSON.stringify(cfg));
    else localStorage.removeItem(SCHOOL_CONFIG_KEY);
  } catch {
    /* storage blocked */
  }
}

export const WARD_NAMES = WARDS.map((w) => ({ id: w.id, name: w.name }));
