import { ChapterList } from '../writer/ChapterList'
import { StreamingText } from '../writer/StreamingText'
import { StatusBoard } from './StatusBoard'

export function CenterPanel() {
  return (
    <main className="panel panel-center">
      <StatusBoard />
      <StreamingText />
      <ChapterList />
    </main>
  )
}
