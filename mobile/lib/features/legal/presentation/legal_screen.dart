/// In-app Privacy Policy, Terms of Service & AI Transparency Notice (App Store & Play Store compliance).
library;

import 'package:flutter/material.dart';

class LegalScreen extends StatelessWidget {
  const LegalScreen({super.key, this.initialTab = 0});

  final int initialTab;

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 3,
      initialIndex: initialTab.clamp(0, 2),
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Privacy & Legal'),
          bottom: const TabBar(
            tabs: [
              Tab(text: 'Privacy Policy'),
              Tab(text: 'Terms'),
              Tab(text: 'AI Notice'),
            ],
          ),
        ),
        body: const TabBarView(
          children: [
            _LegalPage(
              title: 'BusinessOS AI Privacy Policy',
              sections: [
                (
                  'Data We Collect',
                  'We store your account identity (full name, email or phone), business workspace records (products, invoices, expenses, customers, suppliers, employees, tasks), and device session metadata required for authentication and multi-tenant isolation.'
                ),
                (
                  'No Third-Party Tracking',
                  'BusinessOS AI does not sell user data, share data with data brokers, or embed third-party advertising SDKs.'
                ),
                (
                  'Microphone & Voice Privacy',
                  'Microphone access is requested only when you tap the mic button inside AI Voice Assistant. Audio retention is OFF by default. Spoken audio is transcribed into an editable transcript before you review or send.'
                ),
                (
                  'Your Rights (Export & Delete)',
                  'You can export your profile data or permanently delete your account anytime inside Profile & Settings -> Account & Privacy -> Delete Account.'
                ),
              ],
            ),
            _LegalPage(
              title: 'Terms of Service',
              sections: [
                (
                  'Workspace Responsibility',
                  'You are responsible for the accuracy of accounting entries, tax rates, payroll configurations, inventory counts, and team access permissions configured within your business.'
                ),
                (
                  'Human-in-the-Loop Confirmation',
                  'AI-generated drafts (invoices, expenses, customers, products, suppliers, leads, tasks) never commit automatically without your explicit confirmation.'
                ),
                (
                  'Regulatory & Tax Compliance',
                  'Payroll rules and tax calculations are user-configurable; consult a qualified accountant for local tax and labour law compliance.'
                ),
              ],
            ),
            _LegalPage(
              title: 'AI Transparency & Safety',
              sections: [
                (
                  'How AI Works',
                  'BusinessOS AI parses your voice/text commands into structured queries or editable drafts backed by verified domain services and role-based permissions.'
                ),
                (
                  'Limitations & Reporting',
                  'AI responses are assistive and may occasionally misinterpret ambiguous phrasing. Always inspect draft summaries before tapping Confirm & Post, and use the Flag button on any reply to report issues.'
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _LegalPage extends StatelessWidget {
  const _LegalPage({required this.title, required this.sections});

  final String title;
  final List<(String, String)> sections;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Text(title, style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 16),
        for (final (heading, body) in sections) ...[
          Text(heading, style: Theme.of(context).textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text(body),
          const SizedBox(height: 16),
        ],
      ],
    );
  }
}
