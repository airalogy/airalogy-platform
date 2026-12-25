declare module "frappe-gantt" {
  interface Task {
    id: string
    name: string
    start: string
    end: string
    dependencies: string[]
    progress: number
  }
  export default class Gantt {
    constructor(
      element: HTMLElement,
      tasks: Task[],
      options: {
        view_mode: string
        upper_header_height: number
        language: string
        readonly_dates: boolean
        readonly_progress: boolean
        move_dependencies: boolean
        popup: () => false
        infinite_padding: boolean
        today_button: boolean
        view_mode_select: boolean
        on_click: (task: Task) => void
        on_date_change: (task: Task, start: Date, end: Date) => void
      },
    )
    gantt_start: Date
    gantt_end: Date
    setup_gantt_dates(refresh: boolean): void
    get_bar(id: string): { update_arrow_position: () => void }
    bind_bar_events(): void
    refresh(tasks: Task[]): void
    change_view_mode(mode: string): void
    set_scroll_position(date: string): void
  }
}
