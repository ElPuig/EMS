import re
import uuid

from odoo import models
from odoo.tools import consteq

# The prefix of the attachments whose image an email carries inside (see EmsAbsenceCover._diagram_html).
INLINE_IMAGE_PREFIX = 'ems-inline-'
IMAGE_LINK = re.compile(r'src="[^"]*?/web/image/(\d+)\?access_token=([\w-]+)"')


class IrMailServer(models.Model):
    """Odoo links a message's images to its own server with an access token, so anybody holding
    the email could open them. An image that shows private data (the centre's timetables) is an
    attachment named with INLINE_IMAGE_PREFIX instead, and the email carries it inside: an inline
    part that the body points to with a `cid:`, which mail clients draw without loading anything
    from outside. Odoo's own screens keep the link (whoever reads the message is logged in)."""
    _inherit = 'ir.mail_server'

    def build_email(self, email_from, email_to, subject, body, *args, **kwargs):
        images = []

        def to_cid(match):
            attachment = self.env['ir.attachment'].sudo().browse(int(match.group(1))).exists()
            if not (attachment and attachment.name.startswith(INLINE_IMAGE_PREFIX) and attachment.access_token
                    and consteq(attachment.access_token, match.group(2))):
                return match.group(0)
            cid = f"{uuid.uuid4().hex}@ems"
            images.append((cid, attachment.mimetype.split('/')[1], attachment.raw))
            return f'src="cid:{cid}"'

        if body and kwargs.get('subtype') == 'html' and '/web/image/' in body:
            body = IMAGE_LINK.sub(to_cid, body)
        message = super().build_email(email_from, email_to, subject, body, *args, **kwargs)
        if images:
            html_part = message.get_body(('html',))
            for cid, subtype, data in images:
                html_part.add_related(data, 'image', subtype, cid=f"<{cid}>", disposition='inline')
        return message
