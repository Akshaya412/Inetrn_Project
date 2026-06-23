import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { CheckSquare, Plus, GripVertical, Clock, Bot } from 'lucide-react';
import { tasksApi } from '../api/client';
import type { Task } from '../types';
import { format } from 'date-fns';
import clsx from 'clsx';
import toast from 'react-hot-toast';

const COLUMNS: { id: Task['status']; label: string; color: string }[] = [
  { id: 'todo', label: '📋 To Do', color: 'border-t-slate-500' },
  { id: 'in_progress', label: '🔄 In Progress', color: 'border-t-blue-500' },
  { id: 'done', label: '✅ Done', color: 'border-t-emerald-500' },
];

const PRIORITY_COLORS: Record<string, string> = {
  critical: 'bg-red-500/20 text-red-400 border-red-500/30',
  high: 'bg-orange-500/20 text-orange-400 border-orange-500/30',
  medium: 'bg-yellow-500/20 text-yellow-400 border-yellow-500/30',
  low: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
};

function TaskCard({ task, onStatusChange }: { task: Task; onStatusChange: (id: string, status: string) => void }) {
  const isOverdue = task.deadline && new Date(task.deadline) < new Date() && task.status !== 'done';

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className={clsx('glass-card p-4 cursor-grab active:cursor-grabbing', isOverdue && 'border-red-500/30')}
    >
      <div className="flex items-start gap-2">
        <GripVertical className="w-4 h-4 text-text-muted shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <p className={clsx('text-sm font-medium leading-tight', task.status === 'done' ? 'line-through text-text-muted' : 'text-text-primary')}>
            {task.title}
          </p>
          {task.description && (
            <p className="text-xs text-text-muted mt-1 line-clamp-2">{task.description}</p>
          )}

          <div className="flex items-center gap-2 mt-2 flex-wrap">
            <span className={`px-2 py-0.5 rounded text-xs border font-medium ${PRIORITY_COLORS[task.priority]}`}>
              {task.priority}
            </span>
            {task.deadline && (
              <span className={clsx('flex items-center gap-1 text-xs', isOverdue ? 'text-red-400' : 'text-text-muted')}>
                <Clock className="w-3 h-3" />
                {format(new Date(task.deadline), 'MMM d')}
                {isOverdue && ' (Overdue)'}
              </span>
            )}
            {task.is_auto_extracted && (
              <span className="flex items-center gap-1 text-xs text-accent-primary/70">
                <Bot className="w-3 h-3" /> AI
              </span>
            )}
          </div>

          {/* Status change buttons */}
          <div className="flex gap-1.5 mt-3">
            {COLUMNS.filter(c => c.id !== task.status).map((col) => (
              <button
                key={col.id}
                onClick={() => onStatusChange(task.id, col.id)}
                className="px-2 py-1 rounded-lg bg-background text-text-muted text-xs hover:text-text-primary border border-border hover:border-accent-primary/30 transition-all"
              >
                → {col.label.split(' ')[1]}
              </button>
            ))}
          </div>
        </div>
      </div>
    </motion.div>
  );
}

export function TasksPage() {
  const [showAddTask, setShowAddTask] = useState(false);
  const [newTask, setNewTask] = useState({ title: '', priority: 'medium', deadline: '' });
  const queryClient = useQueryClient();

  const { data: tasks = [], isLoading } = useQuery<Task[]>({
    queryKey: ['tasks'],
    queryFn: () => tasksApi.list(),
    refetchInterval: 30000,
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => tasksApi.updateStatus(id, status),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['tasks'] }),
    onError: () => toast.error('Failed to update task'),
  });

  const createTaskMutation = useMutation({
    mutationFn: tasksApi.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      setShowAddTask(false);
      setNewTask({ title: '', priority: 'medium', deadline: '' });
      toast.success('Task created');
    },
    onError: () => toast.error('Failed to create task'),
  });

  const getTasksByStatus = (status: Task['status']) =>
    tasks.filter((t) => t.status === status);

  const handleCreateTask = () => {
    if (!newTask.title.trim()) return;
    createTaskMutation.mutate({
      title: newTask.title,
      priority: newTask.priority,
      deadline: newTask.deadline ? new Date(newTask.deadline).toISOString() : undefined,
    });
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <CheckSquare className="w-6 h-6 text-amber-400" /> Tasks
          </h1>
          <p className="text-text-muted text-sm mt-0.5">
            {tasks.length} total · {tasks.filter(t => t.is_auto_extracted).length} AI-extracted
          </p>
        </div>
        <button onClick={() => setShowAddTask(!showAddTask)} className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" /> Add Task
        </button>
      </div>

      {/* Add Task Form */}
      {showAddTask && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-card p-5"
        >
          <h3 className="font-semibold text-text-primary mb-4">New Task</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <input
              type="text"
              placeholder="Task title..."
              value={newTask.title}
              onChange={(e) => setNewTask(p => ({ ...p, title: e.target.value }))}
              className="input-field sm:col-span-3"
            />
            <select
              value={newTask.priority}
              onChange={(e) => setNewTask(p => ({ ...p, priority: e.target.value }))}
              className="input-field"
            >
              <option value="critical">🔴 Critical</option>
              <option value="high">🟠 High</option>
              <option value="medium">🟡 Medium</option>
              <option value="low">🟢 Low</option>
            </select>
            <input
              type="datetime-local"
              value={newTask.deadline}
              onChange={(e) => setNewTask(p => ({ ...p, deadline: e.target.value }))}
              className="input-field"
            />
            <div className="flex gap-2">
              <button onClick={handleCreateTask} disabled={createTaskMutation.isPending} className="btn-primary flex-1">
                Create
              </button>
              <button onClick={() => setShowAddTask(false)} className="btn-secondary flex-1">
                Cancel
              </button>
            </div>
          </div>
        </motion.div>
      )}

      {/* Kanban Board */}
      {isLoading ? (
        <div className="grid grid-cols-3 gap-6">
          {[...Array(3)].map((_, i) => <div key={i} className="glass-card h-64 shimmer" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {COLUMNS.map((col) => {
            const columnTasks = getTasksByStatus(col.id);
            return (
              <div key={col.id} className={`glass-card p-4 border-t-2 ${col.color}`}>
                <div className="flex items-center justify-between mb-4">
                  <h3 className="font-semibold text-text-primary text-sm">{col.label}</h3>
                  <span className="px-2 py-0.5 rounded-full bg-background-elevated text-text-muted text-xs">
                    {columnTasks.length}
                  </span>
                </div>
                <div className="space-y-3 min-h-24">
                  {columnTasks.map((task) => (
                    <TaskCard
                      key={task.id}
                      task={task}
                      onStatusChange={(id, status) => updateStatusMutation.mutate({ id, status })}
                    />
                  ))}
                  {columnTasks.length === 0 && (
                    <div className="flex items-center justify-center h-20 text-text-muted text-xs border-2 border-dashed border-border rounded-xl">
                      Drop tasks here
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
