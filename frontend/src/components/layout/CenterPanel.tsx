import { ChapterList } from '../writer/ChapterList'
import { StreamingText } from '../writer/StreamingText'

export function CenterPanel() {
  return (
    <main className="panel panel-center">
      <StreamingText />
      <ChapterList />
    </main>
  )
}
