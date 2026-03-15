import { SetupScreen } from '../setup/SetupScreen'
import { ChapterList } from '../writer/ChapterList'
import { StreamingText } from '../writer/StreamingText'

type CenterPanelProps = {
  showSetup: boolean
  onStart: () => void
}

export function CenterPanel({ showSetup, onStart }: CenterPanelProps) {
  return (
    <main className="content-column">
      {showSetup ? (
        <SetupScreen onStart={onStart} />
      ) : (
        <>
          <StreamingText />
          <ChapterList />
        </>
      )}
    </main>
  )
}
