import clsx from 'clsx';

interface Props {
  label: string;
  value: string;
  delta?: string;
  deltaClass?: string;
  icon?: string;
}

export default function StatCard({ label, value, delta, deltaClass, icon }: Props) {
  return (
    <div className="card">
      <div className="flex items-center justify-between">
        <div className="text-xs uppercase tracking-wider text-slate-400">{label}</div>
        {icon && <div className="text-lg opacity-80">{icon}</div>}
      </div>
      <div className="mt-2 text-2xl font-semibold">{value}</div>
      {delta && <div className={clsx('text-sm mt-1', deltaClass)}>{delta}</div>}
    </div>
  );
}
