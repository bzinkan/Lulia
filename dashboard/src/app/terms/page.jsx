import LegalPage, { ContactLine, LegalList, LegalSection } from '@/components/LegalPage';

export const metadata = {
  title: 'Terms of Service | Lulia Lesson Lab',
  description: 'The terms for using Lulia Lesson Lab.',
};

export default function TermsPage() {
  return (
    <LegalPage
      title="Terms of Service"
      intro="These terms apply when you use Lulia Lesson Lab. By creating an account or using Lulia, you agree to them. If you do not agree, please do not use Lulia."
    >
      <LegalSection title="Using Lulia">
        <p>Lulia is a tool for teachers and other adult educators. You must be at least 18 to create an account. You are responsible for keeping your sign-in secure and for what happens under your account.</p>
        <p>We are always improving Lulia, so features may change, pause or end.</p>
      </LegalSection>

      <LegalSection title="Your content">
        <p>You keep ownership of what you upload and create. You give us permission to store, process and display it, and to send it to the providers named in our <a href="/privacy" className="underline">Privacy Policy</a>, only as needed to run Lulia for you.</p>
        <p>Only upload material you have the right to use. If you add student information, you are responsible for having permission to do so under your school&apos;s rules and the laws that apply to you.</p>
      </LegalSection>

      <LegalSection title="AI can be wrong">
        <p>Lulia uses AI to draft materials, answer keys, readings of handwriting and grades. These drafts can contain mistakes. Please review them before you use them with students. You are responsible for the final materials you use and every grade you approve.</p>
      </LegalSection>

      <LegalSection title="What you may not do">
        <LegalList items={[
          'Break the law or violate anyone else’s rights.',
          'Upload harmful, abusive or sexually explicit content, or anything that exploits a child.',
          'Try to get into another person’s account or data, or get around Lulia’s security or usage limits.',
          'Disrupt the service, or copy it at scale with bots or scrapers.',
          'Resell Lulia without our written permission.',
        ]} />
      </LegalSection>

      <LegalSection title="Fees">
        <p>Lulia is currently free. If we introduce paid plans, we will tell you the price and terms first, and you can choose whether to subscribe.</p>
      </LegalSection>

      <LegalSection title="Suspension and ending your account">
        <p>You can stop using Lulia at any time and ask us to delete your account. We may suspend or end access if you break these terms, if needed to protect people or the service, or if we stop offering Lulia. When we reasonably can, we will give you a chance to save your work.</p>
      </LegalSection>

      <LegalSection title="No warranty">
        <p>Lulia is provided &ldquo;as is&rdquo; and &ldquo;as available.&rdquo; To the extent the law allows, we make no promises that it will be uninterrupted, error-free or suited to a particular purpose.</p>
      </LegalSection>

      <LegalSection title="Limit of liability">
        <p>To the extent the law allows, Lulia Lesson Lab is not liable for indirect or consequential losses, such as lost data or lost profits. Our total liability for any claim is limited to the greater of what you paid us in the 12 months before the claim or $50. Some places do not allow these limits, so they may not apply to you.</p>
      </LegalSection>

      <LegalSection title="Changes and contact">
        <p>We may update these terms. If a change is important, we will tell you in Lulia or by email before it takes effect. Continuing to use Lulia after that means you accept the new terms.</p>
        <p>Questions: <ContactLine />.</p>
      </LegalSection>
    </LegalPage>
  );
}
