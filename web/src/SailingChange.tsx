import { SERVICE_STATUS, localTime, mainlandPort, type Port, type Sailing } from './predictions'

type Props = {
  sailing: Sailing
  port: Port
  changedBy: string
}

/** What a CalMac notice changed about a sailing, as it matters to someone looking at one port's page. */
export function SailingChange({ sailing, port, changedBy }: Props) {
  const switched = sailing.usual_port === port
  const newPort = mainlandPort(sailing)
  const toBrodick = sailing.destination === 'Brodick'
  const sameRoute = switched || !sailing.usual_port

  return (
    <div className="change">
      <strong>
        {switched ? `${toBrodick ? 'Leaves from' : 'Arrives at'} ${newPort}, not ${port}` : 'New sailing'}
      </strong>
      {sailing.moved_from && sameRoute && <span>Moved from {localTime(sailing.moved_from)}</span>}
      {!sameRoute && <span>Diverted from {sailing.usual_port}</span>}
      {switched && sailing.bus && (
        <span>
          Shuttle bus to {toBrodick ? newPort : port} leaves {toBrodick ? port : newPort} at {localTime(sailing.bus)}
        </span>
      )}
      <a href={SERVICE_STATUS}>CalMac notice: {changedBy}</a>
    </div>
  )
}
