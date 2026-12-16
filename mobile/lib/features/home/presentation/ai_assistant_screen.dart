/// Phase 4 AI Voice Assistant — Speech/Transcript + Draft Confirmation + TTS (SRS §5, §13).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../../core/network/phase4_models.dart';
import '../../../core/providers/providers.dart';
import '../../../core/theme/app_theme.dart';
import '../../ai/data/ai_repository.dart';
import '../../ai/data/voice_bridge.dart';

class AiAssistantScreen extends ConsumerStatefulWidget {
  const AiAssistantScreen({super.key});

  @override
  ConsumerState<AiAssistantScreen> createState() => _AiAssistantScreenState();
}

class _AiAssistantScreenState extends ConsumerState<AiAssistantScreen> {
  final TextEditingController _transcriptCtrl = TextEditingController();
  final ScrollController _scrollCtrl = ScrollController();

  String? _conversationId;
  String _language = 'en';
  bool _autoTts = false;
  bool _retainAudio = false;
  bool _listening = false;
  bool _sending = false;
  bool _loadingHistory = false;
  bool _micRationaleAccepted = false;

  String? _rawSttTranscript;
  double _sttConfidence = 1.0;
  String _sttProvider = 'text';

  List<AIMessage> _messages = [];
  List<AIConversation> _conversations = [];
  final Map<String, String> _draftIdempotencyKeys = {};

  static const _quickPrompts = [
    ('Aaj kitni sale hui?', 'roman_ur'),
    ('Customer add kro Ali naam ka', 'roman_ur'),
    ('Add product Shampoo 350', 'en'),
    ('Kal 3,500 rupay ka petrol expense add karo', 'roman_ur'),
    ('Ali ko 12,000 ki invoice bana do', 'roman_ur'),
    ('Ali ko 5 hazar add kar do', 'roman_ur'),
  ];

  @override
  void initState() {
    super.initState();
    Future.microtask(_loadConversations);
  }

  @override
  void dispose() {
    _transcriptCtrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadConversations() async {
    try {
      final list = await ref.read(aiRepositoryProvider).listConversations();
      if (!mounted) return;
      setState(() => _conversations = list);
    } catch (_) {
      // Initial load may fail silently if user has no active business yet
    }
  }

  Future<void> _openConversation(String id) async {
    setState(() => _loadingHistory = true);
    try {
      final msgs = await ref.read(aiRepositoryProvider).getMessages(id);
      if (!mounted) return;
      setState(() {
        _conversationId = id;
        _messages = msgs;
      });
      _scrollToBottom();
    } catch (e) {
      _showSnack(e.toString());
    } finally {
      if (mounted) setState(() => _loadingHistory = false);
    }
  }

  void _startNewConversation() {
    setState(() {
      _conversationId = null;
      _messages = [];
      _rawSttTranscript = null;
      _sttProvider = 'text';
      _sttConfidence = 1.0;
    });
  }

  Future<void> _captureVoice() async {
    if (_listening) return;
    if (!_micRationaleAccepted) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Microphone Permission'),
          content: const Text(
            'BusinessOS AI uses your microphone only while you speak a command to turn it into editable text. Audio is not retained unless you turn on "Retain audio".',
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Not now')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Continue')),
          ],
        ),
      );
      if (ok != true || !mounted) return;
      _micRationaleAccepted = true;
    }
    setState(() => _listening = true);
    final res = await ref.read(voiceBridgeProvider).listen(language: _language);
    if (!mounted) return;
    setState(() => _listening = false);

    if (res.errorMessage != null) {
      _showSnack(res.errorMessage!);
      return;
    }
    if (res.text.trim().isEmpty) {
      _showSnack('No speech captured. You can type or tap the mic again.');
      return;
    }
    setState(() {
      _transcriptCtrl.text = res.text.trim();
      _rawSttTranscript = res.text.trim();
      _sttConfidence = res.confidence;
      _sttProvider = 'android_speech';
    });
  }

  Future<void> _sendTranscript([String? overrideText]) async {
    final text = (overrideText ?? _transcriptCtrl.text).trim();
    if (text.isEmpty || _sending) return;

    setState(() => _sending = true);
    try {
      final res = await ref.read(aiRepositoryProvider).sendCommand(
            text: text,
            rawTranscript: _rawSttTranscript ?? text,
            conversationId: _conversationId,
            language: _language,
            confidence: _sttConfidence,
            sttProvider: _rawSttTranscript != null ? _sttProvider : 'text',
            retainAudio: _retainAudio,
          );
      if (!mounted) return;
      setState(() {
        _conversationId = res.conversationId;
        _messages = [..._messages, res.userMessage, res.assistantMessage];
        if (overrideText == null) {
          _transcriptCtrl.clear();
          _rawSttTranscript = null;
          _sttProvider = 'text';
          _sttConfidence = 1.0;
        }
      });
      _scrollToBottom();
      _loadConversations();
      if (_autoTts) {
        ref.read(voiceBridgeProvider).speak(res.assistantMessage.content, language: _language);
      }
    } catch (e) {
      _showSnack(e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _applyClarification(String msgId, AIActionDraft draft, ClarificationOption opt) async {
    setState(() => _sending = true);
    try {
      final updates = <String, dynamic>{};
      String? newActionType;
      if (opt.field == 'action_type') {
        newActionType = opt.value.toString();
      } else {
        updates[opt.field] = opt.value;
      }
      final updated = await ref.read(aiRepositoryProvider).updateDraft(
            draft.id,
            payloadUpdates: updates,
            actionType: newActionType,
          );
      if (!mounted) return;
      _replaceMessageDraft(msgId, updated);
    } catch (e) {
      _showSnack(e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _editDraftDialog(String msgId, AIActionDraft draft) async {
    final nameCtrl = TextEditingController(text: (draft.payload['name'] ?? '').toString());
    final phoneCtrl = TextEditingController(text: (draft.payload['phone'] ?? '').toString());
    final skuCtrl = TextEditingController(text: (draft.payload['sku'] ?? '').toString());
    final amountCtrl = TextEditingController(
      text: (draft.payload['amount'] ?? draft.payload['unit_price'] ?? draft.payload['sale_price'] ?? '').toString(),
    );
    final descCtrl = TextEditingController(
      text: (draft.payload['description'] ?? '').toString(),
    );
    final qtyCtrl = TextEditingController(
      text: (draft.payload['quantity'] ?? '1').toString(),
    );
    String paymentMethod = (draft.payload['payment_method'] ?? 'cash').toString();

    final isCustomer = draft.actionType == 'create_customer';
    final isProduct = draft.actionType == 'create_product';
    final isSupplier = draft.actionType == 'create_supplier';
    final isCategory = draft.actionType == 'create_category';
    final isEmployee = draft.actionType == 'create_employee';
    final isProject = draft.actionType == 'create_project';
    final hasSimpleName = isCustomer || isProduct || isSupplier || isCategory || isProject;

    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Edit Draft Details'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (hasSimpleName || isEmployee) ...[
                  TextField(
                    controller: isEmployee ? descCtrl : nameCtrl,
                    decoration: InputDecoration(
                      labelText: isCustomer
                          ? 'Customer Name'
                          : isProduct
                              ? 'Product Name'
                              : isSupplier
                                  ? 'Supplier Name'
                                  : isCategory
                                      ? 'Category Name'
                                      : isEmployee
                                          ? 'Employee Full Name'
                                          : 'Project Name',
                    ),
                  ),
                  const SizedBox(height: 10),
                ],
                if (isCustomer || isSupplier)
                  TextField(
                    controller: phoneCtrl,
                    keyboardType: TextInputType.phone,
                    decoration: const InputDecoration(labelText: 'Phone (optional)'),
                  ),
                if (isProduct) ...[
                  TextField(
                    controller: amountCtrl,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Sale Price'),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: skuCtrl,
                    decoration: const InputDecoration(labelText: 'SKU (optional)'),
                  ),
                ],
                if (!hasSimpleName && !isEmployee && draft.actionType != 'create_stock_transfer')
                  TextField(
                    controller: amountCtrl,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Amount / Price'),
                  ),
                if (draft.actionType == 'create_sale_invoice' || draft.actionType == 'create_stock_transfer') ...[
                  const SizedBox(height: 10),
                  TextField(
                    controller: qtyCtrl,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(labelText: 'Quantity'),
                  ),
                ],
                if (draft.actionType == 'create_sale_invoice') ...[
                  const SizedBox(height: 10),
                  DropdownButtonFormField<String>(
                    value: paymentMethod == 'credit' ? 'credit' : 'cash',
                    decoration: const InputDecoration(labelText: 'Payment Method'),
                    items: const [
                      DropdownMenuItem(value: 'cash', child: Text('Cash (Paid now)')),
                      DropdownMenuItem(value: 'credit', child: Text('Credit (Unpaid / Ledger)')),
                    ],
                    onChanged: (v) {
                      if (v != null) setDialogState(() => paymentMethod = v);
                    },
                  ),
                ],
                if (!hasSimpleName && !isEmployee) ...[
                  const SizedBox(height: 10),
                  TextField(
                    controller: descCtrl,
                    decoration: const InputDecoration(labelText: 'Description / Notes'),
                  ),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
          ],
        ),
      ),
    );

    if (saved != true || !mounted) return;
    final updates = <String, dynamic>{};
    if (isCustomer || isSupplier) {
      if (nameCtrl.text.trim().isNotEmpty) updates['name'] = nameCtrl.text.trim();
      updates['phone'] = phoneCtrl.text.trim();
    } else if (isCategory) {
      if (nameCtrl.text.trim().isNotEmpty) updates['name'] = nameCtrl.text.trim();
    } else if (isEmployee) {
      if (descCtrl.text.trim().isNotEmpty) updates['full_name'] = descCtrl.text.trim();
      if (amountCtrl.text.trim().isNotEmpty) updates['base_salary'] = amountCtrl.text.trim();
    } else if (isProject) {
      if (nameCtrl.text.trim().isNotEmpty) updates['name'] = nameCtrl.text.trim();
      if (amountCtrl.text.trim().isNotEmpty) updates['budget'] = amountCtrl.text.trim();
    } else if (isProduct) {
      if (nameCtrl.text.trim().isNotEmpty) updates['name'] = nameCtrl.text.trim();
      updates['sale_price'] = amountCtrl.text.trim().isEmpty ? '0' : amountCtrl.text.trim();
      if (skuCtrl.text.trim().isNotEmpty) updates['sku'] = skuCtrl.text.trim();
    } else if (draft.actionType == 'create_expense') {
      updates['description'] = descCtrl.text.trim();
      if (amountCtrl.text.trim().isNotEmpty) updates['amount'] = amountCtrl.text.trim();
    } else if (draft.actionType == 'create_sale_invoice') {
      updates['description'] = descCtrl.text.trim();
      if (amountCtrl.text.trim().isNotEmpty) {
        updates['unit_price'] = amountCtrl.text.trim();
        updates['paid_amount'] = paymentMethod == 'credit' ? '0' : amountCtrl.text.trim();
      }
      updates['payment_method'] = paymentMethod;
      if (qtyCtrl.text.trim().isNotEmpty) updates['quantity'] = qtyCtrl.text.trim();
    } else if (draft.actionType == 'create_stock_transfer') {
      updates['description'] = descCtrl.text.trim();
      if (qtyCtrl.text.trim().isNotEmpty) updates['quantity'] = qtyCtrl.text.trim();
    }

    try {
      final updated = await ref.read(aiRepositoryProvider).updateDraft(draft.id, payloadUpdates: updates);
      if (!mounted) return;
      _replaceMessageDraft(msgId, updated);
    } catch (e) {
      _showSnack(e.toString());
    }
  }

  Future<void> _confirmDraft(String msgId, AIActionDraft draft) async {
    final key = _draftIdempotencyKeys.putIfAbsent(
      draft.id,
      () => 'confirm-${draft.id}-${DateTime.now().microsecondsSinceEpoch}',
    );
    setState(() => _sending = true);
    try {
      final confirmed = await ref.read(aiRepositoryProvider).confirmDraft(draft.id, idempotencyKey: key);
      if (!mounted) return;
      _replaceMessageDraft(msgId, confirmed);
      _showSnack('Action confirmed and posted.');
    } catch (e) {
      _showSnack(e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  Future<void> _cancelDraft(String msgId, AIActionDraft draft) async {
    setState(() => _sending = true);
    try {
      final cancelled = await ref.read(aiRepositoryProvider).cancelDraft(draft.id);
      if (!mounted) return;
      _replaceMessageDraft(msgId, cancelled);
    } catch (e) {
      _showSnack(e.toString());
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  void _replaceMessageDraft(String msgId, AIActionDraft updatedDraft) {
    setState(() {
      _messages = _messages
          .map((m) => m.id == msgId ? m.copyWith(draft: updatedDraft) : m)
          .toList();
    });
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  void _showSnack(String msg) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  void _showHistorySheet() {
    showModalBottomSheet<void>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: const Icon(Icons.add_comment_outlined),
              title: const Text('New conversation'),
              onTap: () {
                Navigator.pop(ctx);
                _startNewConversation();
              },
            ),
            const Divider(height: 1),
            if (_conversations.isEmpty)
              const Padding(
                padding: EdgeInsets.all(20),
                child: Text('No previous AI conversations yet.'),
              )
            else
              Flexible(
                child: ListView.builder(
                  shrinkWrap: true,
                  itemCount: _conversations.length,
                  itemBuilder: (_, i) {
                    final c = _conversations[i];
                    return ListTile(
                      leading: const Icon(Icons.chat_bubble_outline),
                      title: Text(c.title, maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text('Language: ${c.language}'),
                      selected: c.id == _conversationId,
                      onTap: () {
                        Navigator.pop(ctx);
                        _openConversation(c.id);
                      },
                    );
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final settingsMap = ref.watch(businessSettingsProvider);
    final aiEnabled = (settingsMap['feature_ai_assistant'] ?? 'true').toLowerCase() == 'true';
    if (!aiEnabled) {
      return Scaffold(
        appBar: AppBar(title: const Text('AI Voice Assistant')),
        body: const Center(
          child: Padding(
            padding: EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.mic_off_outlined, size: 56, color: Colors.grey),
                SizedBox(height: 12),
                Text('AI Assistant is disabled'),
                SizedBox(height: 6),
                Text(
                  'Turn AI Voice Assistant back ON in Profile & Settings -> Feature Controls.',
                  textAlign: TextAlign.center,
                ),
              ],
            ),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('AI Voice Assistant'),
        actions: [
          IconButton(
            tooltip: _autoTts ? 'Voice readback ON' : 'Voice readback OFF',
            icon: Icon(_autoTts ? Icons.volume_up : Icons.volume_off_outlined),
            onPressed: () {
              setState(() => _autoTts = !_autoTts);
              if (!_autoTts) ref.read(voiceBridgeProvider).stopSpeaking();
            },
          ),
          IconButton(
            tooltip: 'Conversation history',
            icon: const Icon(Icons.history),
            onPressed: _showHistorySheet,
          ),
          IconButton(
            tooltip: 'New chat',
            icon: const Icon(Icons.add_comment_outlined),
            onPressed: _startNewConversation,
          ),
        ],
      ),
      body: Column(
        children: [
          // Language & privacy control bar (SRS §5.2)
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: Row(
                children: [
                  for (final entry in const [
                    ('en', 'English'),
                    ('roman_ur', 'Roman Urdu'),
                    ('ur', 'اردو'),
                  ])
                    Padding(
                      padding: const EdgeInsets.only(right: 6),
                      child: ChoiceChip(
                        label: Text(entry.$2),
                        selected: _language == entry.$1,
                        onSelected: (_) => setState(() => _language = entry.$1),
                      ),
                    ),
                  FilterChip(
                    label: const Text('Retain audio'),
                    selected: _retainAudio,
                    onSelected: (v) => setState(() => _retainAudio = v),
                  ),
                ],
              ),
            ),
          ),

          // Main chat timeline or empty welcome state
          Expanded(
            child: _loadingHistory
                ? const Center(child: CircularProgressIndicator())
                : _messages.isEmpty
                    ? _EmptyAssistantState(
                        onPromptTap: (text, lang) {
                          setState(() {
                            _language = lang;
                            _transcriptCtrl.text = text;
                          });
                        },
                        quickPrompts: _quickPrompts,
                      )
                    : ListView.builder(
                        controller: _scrollCtrl,
                        padding: const EdgeInsets.all(12),
                        itemCount: _messages.length,
                        itemBuilder: (_, i) {
                          final msg = _messages[i];
                          return _MessageBubble(
                            message: msg,
                            busy: _sending,
                            onSpeak: () => ref.read(voiceBridgeProvider).speak(msg.content, language: _language),
                            onFlag: () async {
                              try {
                                await ref.read(aiRepositoryProvider).flagMessage(msg.id);
                                _showSnack('Response flagged for review. Thank you.');
                              } catch (e) {
                                _showSnack('$e');
                              }
                            },
                            onClarify: (opt) => _applyClarification(msg.id, msg.draft!, opt),
                            onEditDraft: () => _editDraftDialog(msg.id, msg.draft!),
                            onConfirmDraft: () => _confirmDraft(msg.id, msg.draft!),
                            onCancelDraft: () => _cancelDraft(msg.id, msg.draft!),
                            onNavigate: (route) => context.push(route),
                          );
                        },
                      ),
          ),

          // Editable transcript + microphone + send composer (SRS §5.2)
          SafeArea(
            top: false,
            child: Container(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 10),
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.surfaceContainerLow,
                border: Border(top: BorderSide(color: Theme.of(context).dividerColor)),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (_rawSttTranscript != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 4),
                      child: Row(
                        children: [
                          const Icon(Icons.graphic_eq, size: 14, color: AppColors.primary),
                          const SizedBox(width: 4),
                          Text(
                            'Voice transcript captured (${(_sttConfidence * 100).toStringAsFixed(0)}%) — edit before sending',
                            style: Theme.of(context).textTheme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                  Row(
                    children: [
                      IconButton.filledTonal(
                        tooltip: 'Speak command',
                        onPressed: _listening || _sending ? null : _captureVoice,
                        icon: Icon(_listening ? Icons.hearing : Icons.mic, color: AppColors.primary),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          key: const Key('ai_transcript_field'),
                          controller: _transcriptCtrl,
                          minLines: 1,
                          maxLines: 3,
                          textInputAction: TextInputAction.send,
                          onSubmitted: (_) => _sendTranscript(),
                          decoration: const InputDecoration(
                            hintText: 'Speak or edit command (English / Roman Urdu / اردو)…',
                            isDense: true,
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(
                        key: const Key('ai_send_button'),
                        onPressed: _sending ? null : () => _sendTranscript(),
                        child: _sending
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Icon(Icons.send),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _EmptyAssistantState extends StatelessWidget {
  const _EmptyAssistantState({
    required this.onPromptTap,
    required this.quickPrompts,
  });

  final void Function(String text, String lang) onPromptTap;
  final List<(String, String)> quickPrompts;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      children: [
        const Center(
          child: CircleAvatar(
            radius: 26,
            backgroundColor: Color(0x1A0E7C86),
            child: Icon(Icons.mic, size: 28, color: AppColors.primary),
          ),
        ),
        const SizedBox(height: 10),
        Text(
          'Speak or type to run your business',
          textAlign: TextAlign.center,
          style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 4),
        const Text(
          'Ask for sales & profit summaries, find low stock, or prepare drafts with confirmation before posting.',
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: 14),
        Text('Try a command:', style: Theme.of(context).textTheme.titleSmall),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final p in quickPrompts)
              ActionChip(
                label: Text(p.$1),
                onPressed: () => onPromptTap(p.$1, p.$2),
              ),
          ],
        ),
      ],
    );
  }
}

class _MessageBubble extends StatelessWidget {
  const _MessageBubble({
    required this.message,
    required this.busy,
    required this.onSpeak,
    required this.onFlag,
    required this.onClarify,
    required this.onEditDraft,
    required this.onConfirmDraft,
    required this.onCancelDraft,
    required this.onNavigate,
  });

  final AIMessage message;
  final bool busy;
  final VoidCallback onSpeak;
  final VoidCallback onFlag;
  final void Function(ClarificationOption opt) onClarify;
  final VoidCallback onEditDraft;
  final VoidCallback onConfirmDraft;
  final VoidCallback onCancelDraft;
  final void Function(String route) onNavigate;

  @override
  Widget build(BuildContext context) {
    final isUser = message.role == 'user';
    final scheme = Theme.of(context).colorScheme;
    final routeHint = message.metadata['route'] as String?;

    return Align(
      alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 6),
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.88),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: isUser ? AppColors.primary : scheme.surfaceContainerHighest,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: Text(
                    message.content,
                    style: TextStyle(color: isUser ? Colors.white : scheme.onSurface),
                  ),
                ),
                if (!isUser) ...[
                  IconButton(
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                    iconSize: 18,
                    tooltip: 'Read aloud',
                    icon: const Icon(Icons.volume_up_outlined),
                    onPressed: onSpeak,
                  ),
                  const SizedBox(width: 6),
                  IconButton(
                    padding: EdgeInsets.zero,
                    constraints: const BoxConstraints(),
                    iconSize: 16,
                    tooltip: 'Report inaccurate reply',
                    icon: const Icon(Icons.flag_outlined),
                    onPressed: onFlag,
                  ),
                ],
              ],
            ),
            if (!isUser && routeHint != null && routeHint.isNotEmpty) ...[
              const SizedBox(height: 8),
              OutlinedButton.icon(
                onPressed: () => onNavigate(routeHint),
                icon: const Icon(Icons.open_in_new, size: 16),
                label: Text('Open ${routeHint.replaceAll('/', '').toUpperCase()}'),
              ),
            ],
            if (message.draft != null) ...[
              const SizedBox(height: 10),
              _DraftCard(
                draft: message.draft!,
                busy: busy,
                onClarify: onClarify,
                onEdit: onEditDraft,
                onConfirm: onConfirmDraft,
                onCancel: onCancelDraft,
                onNavigate: onNavigate,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _DraftCard extends StatelessWidget {
  const _DraftCard({
    required this.draft,
    required this.busy,
    required this.onClarify,
    required this.onEdit,
    required this.onConfirm,
    required this.onCancel,
    required this.onNavigate,
  });

  final AIActionDraft draft;
  final bool busy;
  final void Function(ClarificationOption opt) onClarify;
  final VoidCallback onEdit;
  final VoidCallback onConfirm;
  final VoidCallback onCancel;
  final void Function(String route) onNavigate;

  Color _statusColor() {
    switch (draft.status) {
      case 'confirmed':
        return AppColors.success;
      case 'needs_clarification':
        return AppColors.warning;
      case 'cancelled':
      case 'blocked':
        return AppColors.danger;
      default:
        return AppColors.info;
    }
  }

  String _statusLabel() {
    switch (draft.status) {
      case 'confirmed':
        return 'Confirmed';
      case 'needs_clarification':
        return 'Needs Clarification';
      case 'cancelled':
        return 'Cancelled';
      case 'blocked':
        return 'Blocked';
      default:
        return 'Pending Confirmation';
    }
  }

  String? _resultRoute() {
    if (draft.resultEntityType == 'sales_invoice' && draft.resultEntityId != null) {
      return '/sales/invoices/${draft.resultEntityId}';
    }
    if (draft.resultEntityType == 'expense') return '/finance';
    if (draft.resultEntityType == 'stock_transfer' ||
        draft.resultEntityType == 'product' ||
        draft.resultEntityType == 'category') return '/inventory';
    if (draft.resultEntityType == 'customer' || draft.resultEntityType == 'lead') return '/customers';
    if (draft.resultEntityType == 'supplier' || draft.resultEntityType == 'purchase_order') return '/purchases';
    if (draft.resultEntityType == 'employee') return '/hr';
    if (draft.resultEntityType == 'task' || draft.resultEntityType == 'project') return '/tasks';
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final canAct = draft.status == 'draft' || draft.status == 'needs_clarification';
    final resultRoute = _resultRoute();

    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Chip(
                  label: Text(_statusLabel(), style: const TextStyle(fontSize: 12)),
                  backgroundColor: _statusColor().withValues(alpha: 0.14),
                  side: BorderSide(color: _statusColor()),
                  visualDensity: VisualDensity.compact,
                ),
                const Spacer(),
                Text(
                  '${(draft.confidence * 100).toStringAsFixed(0)}% conf.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ),
            const SizedBox(height: 6),
            Text(draft.summaryText, style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            _PayloadSummary(payload: draft.payload),
            if (draft.status == 'needs_clarification' && draft.clarificationOptions.isNotEmpty) ...[
              const SizedBox(height: 10),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                children: [
                  for (final opt in draft.clarificationOptions)
                    ActionChip(
                      label: Text(opt.label),
                      onPressed: busy ? null : () => onClarify(opt),
                    ),
                ],
              ),
            ],
            if (canAct) ...[
              const SizedBox(height: 10),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  OutlinedButton.icon(
                    onPressed: busy ? null : onEdit,
                    icon: const Icon(Icons.edit_outlined, size: 18),
                    label: const Text('Edit'),
                  ),
                  if (draft.status == 'draft')
                    FilledButton.icon(
                      key: Key('confirm_draft_${draft.id}'),
                      onPressed: busy ? null : onConfirm,
                      icon: const Icon(Icons.check_circle_outline, size: 18),
                      label: const Text('Confirm & Post'),
                    ),
                  TextButton(
                    onPressed: busy ? null : onCancel,
                    child: const Text('Cancel'),
                  ),
                ],
              ),
            ],
            if (draft.status == 'confirmed' && resultRoute != null) ...[
              const SizedBox(height: 8),
              FilledButton.tonalIcon(
                onPressed: () => onNavigate(resultRoute),
                icon: const Icon(Icons.receipt_long_outlined, size: 18),
                label: const Text('View Created Record'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _PayloadSummary extends StatelessWidget {
  const _PayloadSummary({required this.payload});

  final Map<String, dynamic> payload;

  @override
  Widget build(BuildContext context) {
    final rows = <(String, String)>[];
    void addIf(String label, dynamic v) {
      if (v != null && v.toString().trim().isNotEmpty) rows.add((label, v.toString()));
    }

    addIf('Name', payload['name'] ?? payload['full_name'] ?? payload['title']);
    addIf('Supplier', payload['supplier_name']);
    addIf('Phone', payload['phone']);
    addIf('Sale Price', payload['sale_price']);
    addIf('Unit Cost', payload['unit_cost']);
    addIf('Base Salary', payload['base_salary']);
    addIf('Budget', payload['budget']);
    addIf('SKU', payload['sku']);
    addIf('Customer', payload['customer_name']);
    addIf('Product', payload['product_name']);
    addIf('Quantity', payload['quantity']);
    addIf('Amount', payload['amount'] ?? payload['unit_price']);
    addIf('Date', payload['expense_date']);
    addIf('Category', payload['category_label']);
    addIf('Paid From', payload['paid_from_label']);
    addIf('From', payload['from_warehouse_name']);
    addIf('To', payload['to_warehouse_name']);
    addIf('Payment', payload['payment_method']);

    if (rows.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final r in rows)
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: Text('${r.$1}: ${r.$2}', style: Theme.of(context).textTheme.bodySmall),
          ),
      ],
    );
  }
}
