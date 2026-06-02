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
        <div className="h-section">{label}</div>
        {icon && <div className="text-lg opacity-60">{icon}</div>}
      </div>
      <div className="num-xl mt-1.5">{value}</div>
      {delta && <div className={clsx('text-sm mt-0.5 font-mono tabular-nums', deltaClass)}>{delta}</div>}
    </div>
  );
}
