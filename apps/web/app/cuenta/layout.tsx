import { RequireSignIn } from '@/components/RequireSignIn';

/** Every page under /cuenta is for signed-in people; this is their only guard. */
export default function CuentaLayout({ children }: { children: React.ReactNode }) {
    return <RequireSignIn>{children}</RequireSignIn>;
}
