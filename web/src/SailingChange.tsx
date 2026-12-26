import { SERVICE_STATUS, describeChange, localTime, mainlandPort, type Port, type Sailing } from './predictions'

type Props = {
  sailing: Sailing
  port: Port
  changedBy: string
}

/** What a CalMac notice changed about a sailing, and the shuttle bus that connects with it. */
export function SailingChange({ sailing, port, changedBy }: Props) {
  const newPort = mainlandPort(sailing)
  const toBrodick = sailing.destination === 'Brodick'

  return (
    <div className="change">
      {describeChange(sailing, port).map((change) => <strong key={change}>{change}</strong>)}
      {sailing.usual_port === port && sailing.bus && (
        <span>
          Shuttle bus to {toBrodick ? newPort : port} leaves {toBrodick ? port : newPort} at {localTime(sailing.bus)}
        </span>
      )}
      <a href={SERVICE_STATUS}>CalMac notice: {changedBy}</a>
    </div>
  )
}
