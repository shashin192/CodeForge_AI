import { BookOpen, Bot, FolderGit2, History, LayoutDashboard, ListChecks, ScanSearch, Settings } from 'lucide-react';

export const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/repositories', label: 'Repositories', icon: FolderGit2 },
  { to: '/agents', label: 'AI Agents', icon: Bot },
  { to: '/analysis', label: 'Analysis', icon: ScanSearch },
  { to: '/findings', label: 'Findings', icon: ListChecks },
  { to: '/history', label: 'History', icon: History },
  { to: '/documentation', label: 'Documentation', icon: BookOpen },
  { to: '/settings', label: 'Settings', icon: Settings },
];
