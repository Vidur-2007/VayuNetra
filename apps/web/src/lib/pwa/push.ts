// Web Push subscribe -> POST /api/push/subscribe (D4, master §8.2). No VAPID key is issued yet (that comes
// from B at integration); this degrades to "permission granted, no subscription sent" until
// VITE_VAPID_PUBLIC_KEY exists, so the call path is real and ready rather than stubbed out.
import { api } from '@/lib/api/endpoints';

export type PushResult = 'subscribed' | 'denied' | 'unsupported' | 'no-vapid-key';

function urlBase64ToUint8Array(base64: string): Uint8Array {
  const padding = '='.repeat((4 - (base64.length % 4)) % 4);
  const base64Safe = (base64 + padding).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(base64Safe);
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

export async function subscribeToPush(): Promise<PushResult> {
  if (typeof window === 'undefined' || !('Notification' in window) || !('serviceWorker' in navigator)) {
    return 'unsupported';
  }
  const permission = await Notification.requestPermission();
  if (permission !== 'granted') return 'denied';

  const vapidKey = import.meta.env.VITE_VAPID_PUBLIC_KEY as string | undefined;
  if (!vapidKey) return 'no-vapid-key';

  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(vapidKey) as BufferSource,
  });
  await api.pushSubscribe(subscription.toJSON());
  return 'subscribed';
}
