/// Tasks & Projects screen — Projects with budget & Tasks with status toggling (SRS §4.9).
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/phase5_models.dart';
import '../../phase5/data/phase5_repository.dart';

class TasksScreen extends ConsumerStatefulWidget {
  const TasksScreen({super.key});

  @override
  ConsumerState<TasksScreen> createState() => _TasksScreenState();
}

class _TasksScreenState extends ConsumerState<TasksScreen> {
  List<TaskModel> _tasks = const [];
  List<ProjectModel> _projects = const [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final p5 = ref.read(phase5RepoProvider);
      final res = await Future.wait([p5.listTasks(), p5.listProjects()]);
      if (!mounted) return;
      setState(() {
        _tasks = res[0] as List<TaskModel>;
        _projects = res[1] as List<ProjectModel>;
        _loading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _newTaskDialog() async {
    final titleCtrl = TextEditingController();
    var priority = 'medium';
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setS) => AlertDialog(
          title: const Text('New Task'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: titleCtrl, decoration: const InputDecoration(labelText: 'Task Title')),
              const SizedBox(height: 10),
              DropdownButtonFormField<String>(
                value: priority,
                decoration: const InputDecoration(labelText: 'Priority'),
                items: const [
                  DropdownMenuItem(value: 'low', child: Text('Low')),
                  DropdownMenuItem(value: 'medium', child: Text('Medium')),
                  DropdownMenuItem(value: 'high', child: Text('High')),
                  DropdownMenuItem(value: 'urgent', child: Text('Urgent')),
                ],
                onChanged: (v) => setS(() => priority = v ?? 'medium'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Create')),
          ],
        ),
      ),
    );
    if (ok == true && titleCtrl.text.trim().isNotEmpty) {
      await ref.read(phase5RepoProvider).createTask(title: titleCtrl.text.trim(), priority: priority);
      _load();
    }
  }

  Future<void> _newProjectDialog() async {
    final nameCtrl = TextEditingController();
    final budgetCtrl = TextEditingController(text: '0');
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('New Project'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Project Name')),
            const SizedBox(height: 10),
            TextField(controller: budgetCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Budget')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Create')),
        ],
      ),
    );
    if (ok == true && nameCtrl.text.trim().isNotEmpty) {
      await ref.read(phase5RepoProvider).createProject(
            name: nameCtrl.text.trim(),
            budget: double.tryParse(budgetCtrl.text) ?? 0,
          );
      _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Tasks & Projects'),
          bottom: const TabBar(
            tabs: [Tab(text: 'Tasks'), Tab(text: 'Projects')],
          ),
        ),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () {
            showModalBottomSheet<void>(
              context: context,
              builder: (ctx) => SafeArea(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    ListTile(leading: const Icon(Icons.check_box_outlined), title: const Text('New Task'), onTap: () { Navigator.pop(ctx); _newTaskDialog(); }),
                    ListTile(leading: const Icon(Icons.folder_outlined), title: const Text('New Project'), onTap: () { Navigator.pop(ctx); _newProjectDialog(); }),
                  ],
                ),
              ),
            );
          },
          icon: const Icon(Icons.add),
          label: const Text('New'),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : TabBarView(
                children: [
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _tasks.isEmpty
                        ? const Center(child: Text('No tasks yet'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _tasks.length,
                            itemBuilder: (_, i) {
                              final t = _tasks[i];
                              final done = t.status == 'done';
                              return Card(
                                child: CheckboxListTile(
                                  value: done,
                                  title: Text(
                                    t.title,
                                    style: TextStyle(decoration: done ? TextDecoration.lineThrough : null),
                                  ),
                                  subtitle: Text('Priority: ${t.priority} · ${t.status}'),
                                  onChanged: (v) async {
                                    await ref.read(phase5RepoProvider).updateTaskStatus(t.id, v == true ? 'done' : 'todo');
                                    _load();
                                  },
                                ),
                              );
                            },
                          ),
                  ),
                  RefreshIndicator(
                    onRefresh: _load,
                    child: _projects.isEmpty
                        ? const Center(child: Text('No projects yet'))
                        : ListView.builder(
                            padding: const EdgeInsets.all(12),
                            itemCount: _projects.length,
                            itemBuilder: (_, i) {
                              final p = _projects[i];
                              return Card(
                                child: ListTile(
                                  leading: const CircleAvatar(child: Icon(Icons.work_outline)),
                                  title: Text(p.name),
                                  subtitle: Text('Status: ${p.status} · Budget: ${p.budget.toStringAsFixed(0)}'),
                                ),
                              );
                            },
                          ),
                  ),
                ],
              ),
      ),
    );
  }
}
