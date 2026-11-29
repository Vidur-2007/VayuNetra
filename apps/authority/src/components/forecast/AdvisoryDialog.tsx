// "Issue advisory" (C4): a person writes and sends the advisory; B translates it to hi/te (POST /api/alerts).
import { useEffect, useId, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import type { Alert } from '@/contract/types';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog';
import { errorMessage } from '@/lib/api/client';
import { api } from '@/lib/api/endpoints';

interface Props {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  wardId: string;
  wardName: string;
  draft: string;
  defaultSeverity: Alert['severity'];
}

export function AdvisoryDialog({ open, onOpenChange, wardId, wardName, draft, defaultSeverity }: Props) {
  const qc = useQueryClient();
  const [message, setMessage] = useState(draft);
  const [severity, setSeverity] = useState<Alert['severity']>(defaultSeverity);
  const msgId = useId();
  const sevId = useId();
  const send = useMutation({
    mutationFn: () => api.createAlert({ ward_id: wardId, kind: 'episode', severity, message_en: message.trim() }),
    onSuccess: (a) => {
      void qc.invalidateQueries({ queryKey: ['alerts'] });
      toast('Advisory issued', { description: `${wardName} · translated to Hindi and Telugu` });
      return a;
    },
  });

  // Reset only when the dialog opens: later data refreshes must never overwrite what the person typed.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (open && !wasOpen.current) {
      setMessage(draft);
      setSeverity(defaultSeverity);
      send.reset();
    }
    wasOpen.current = open;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const tooShort = message.trim().length < 20;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl" data-testid="advisory-dialog">
        <DialogTitle>Issue advisory · {wardName}</DialogTitle>
        <DialogDescription>Citizens in this ward get it in English, Hindi and Telugu. Nothing is sent until you press Send.</DialogDescription>
        {send.isSuccess ? (
          <div className="grid gap-3" role="status" data-testid="advisory-sent">
            <p className="font-medium">Sent to {wardName}.</p>
            {(['en', 'hi', 'te'] as const).map((l) => (
              <div key={l} className="bg-surface-2 rounded-[10px] p-3">
                <p className="text-text-2 text-[12px]">{l === 'en' ? 'English' : l === 'hi' ? 'Hindi' : 'Telugu'}</p>
                <p lang={l} className="text-[14px] leading-6">
                  {send.data.message[l]}
                </p>
              </div>
            ))}
            <Button variant="secondary" onClick={() => onOpenChange(false)} className="justify-self-end">
              Done
            </Button>
          </div>
        ) : (
          <form
            className="grid gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              if (!tooShort) send.mutate();
            }}
          >
            <div className="grid gap-1">
              <label htmlFor={sevId} className="text-[13px]">
                Severity
              </label>
              <select id={sevId} value={severity} onChange={(e) => setSeverity(e.target.value as Alert['severity'])} className="bg-surface-2 border-line h-11 rounded-[10px] border px-3 text-[15px] md:h-9">
                <option value="info">Information</option>
                <option value="warning">Warning</option>
                <option value="severe">Severe</option>
              </select>
            </div>
            <div className="grid gap-1">
              <label htmlFor={msgId} className="text-[13px]">
                Message (English)
              </label>
              <textarea
                id={msgId}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={5}
                className="bg-surface-2 border-line rounded-[10px] border p-3 text-[15px] leading-6"
                aria-invalid={tooShort}
                aria-describedby={`${msgId}-hint`}
                data-testid="advisory-message"
              />
              <p id={`${msgId}-hint`} className="text-text-2 text-[12px]">
                {tooShort ? 'Write at least 20 characters.' : `${message.trim().length} characters`}
              </p>
            </div>
            {send.isError && (
              <p role="alert" className="bg-surface-2 rounded-[10px] px-3 py-2 text-[13px]">
                Not sent. {errorMessage(send.error)}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <Button variant="ghost" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button type="submit" variant="primary" disabled={tooShort || send.isPending} data-testid="advisory-send">
                {send.isPending ? 'Sending…' : send.isError ? 'Retry send' : 'Send advisory'}
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}
