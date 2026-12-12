import './globals.css';
import './cabinet-shell.css';
import './fieldnotes.css';
import './fieldnotes-workspaces.css';
import QueryProvider from '@/components/QueryProvider';
import { AuthProvider } from '@/components/AuthContext';
import ChromeGate from '@/components/ChromeGate';

export const metadata = {
  title: 'Lulia Lesson Lab — Personal curriculum engine for teachers',
  description: 'A personal curriculum engine for teachers creating standards-aligned weekly teaching materials',
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className="font-sans bg-warm-bg text-text-dark">
        {/* QueryProvider at the top so any descendant can use TanStack Query.
            AuthProvider hydrates the current teacher from /me. ChromeGate then
            decides chrome (bare landing/login/onboarding vs full app shell) and
            gates access (auth + onboarding-complete). */}
        <QueryProvider>
          <AuthProvider>
            <ChromeGate>
              {children}
            </ChromeGate>
          </AuthProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
