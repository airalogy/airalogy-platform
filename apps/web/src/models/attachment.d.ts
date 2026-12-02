declare namespace Api {
  namespace Attachment {
    interface AttachmentItemResponse {
      id: string
      filename: string
      url: string
    }
    interface AttachmentItem {
      content_type?: string
      id: string
      filename: string
      url: string
      airalogy_file_id: string
    }
  }
}
