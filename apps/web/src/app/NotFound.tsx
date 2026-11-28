import { Link } from 'react-router';
import { Button } from '@/design/ui/button';

export function NotFound() {
  return (
    <div data-testid="not-found" className="flex min-h-dvh flex-col items-center justify-center gap-3 p-8 text-center">
      <p className="font-display text-xl font-semibold">Page not found</p>
      <Button asChild>
        <Link to="/">Back to VayuNetra</Link>
      </Button>
    </div>
  );
}
