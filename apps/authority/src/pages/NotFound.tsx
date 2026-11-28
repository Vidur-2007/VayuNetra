import { Link } from 'react-router';
import { EmptyState } from '@/components/StateViews';
import { PageTransition } from '@/components/PageTransition';
import { Button } from '@/components/ui/button';

export default function NotFound() {
  return (
    <PageTransition className="p-4 md:p-6">
      <EmptyState
        title="This page does not exist"
        body="The link may be old. The city map is the place to start."
        action={
          <Button asChild variant="outline" size="sm">
            <Link to="/">Open the city map</Link>
          </Button>
        }
      />
    </PageTransition>
  );
}
