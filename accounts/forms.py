from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils.safestring import mark_safe

from .models import CreatorProfile, Testimonial, User

PASSWORD_HINTS = (
    "At least 8 characters",
    "Not too similar to your other personal information",
    "Not a commonly used password",
    "Not entirely numeric",
)


class SignUpForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("full_name", "email", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = (
                f"{css} w-full rounded-lg border border-gray-300 px-3 py-2 text-sm "
                "outline-none focus:border-brand focus:ring-1 focus:ring-brand"
            ).strip()
        check_svg = (
            '<svg class="mt-0.5 h-3 w-3 shrink-0 text-green-600" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" '
            'aria-hidden="true"><path d="M20 6L9 17l-5-5"/></svg>'
        )
        self.fields["password1"].help_text = mark_safe(
            '<ul class="mt-2 space-y-1 rounded-xl bg-brand-50 p-3 text-xs text-gray-600">'
            + "".join(
                f'<li class="flex items-start gap-1.5">{check_svg}<span>{h}</span></li>'
                for h in PASSWORD_HINTS
            )
            + "</ul>"
        )

    def save(self, commit=True):
        user = super().save(commit=False)
        user.username = user.email
        if commit:
            user.save()
            if user.is_creator:
                CreatorProfile.objects.get_or_create(user=user)
        return user

class UserProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("full_name", "phone", "country", "avatar")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{css} w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-brand focus:ring-1 focus:ring-brand outline-none".strip()

class CreatorProfileForm(forms.ModelForm):
    class Meta:
        model = CreatorProfile
        fields = ("headline", "bio", "website")
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = (
                f"{css} w-full rounded-lg border border-gray-300 px-3 py-2 text-sm "
                "outline-none focus:border-brand focus:ring-1 focus:ring-brand"
            ).strip()


class TestimonialForm(forms.ModelForm):
    """A learner's or creator's quote for the landing page."""

    class Meta:
        model = Testimonial
        fields = ("body", "role_label")
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 5,
                    "maxlength": 600,
                    "placeholder": "e.g. “Finally, a platform where MoMo payments just work and the community keeps me accountable…”",
                }
            ),
            "role_label": forms.TextInput(
                attrs={"placeholder": "e.g. Founding Creator & Instructor (optional)"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = (
                f"{css} w-full rounded-lg border border-gray-300 px-3 py-2 text-sm "
                "outline-none focus:border-brand focus:ring-1 focus:ring-brand"
            ).strip()
        self.fields["body"].help_text = (
            "Share how LearnSasa has benefited you in 600 characters or less."
        )
        self.fields["role_label"].required = False

    def clean_body(self):
        return self.cleaned_data["body"].strip()
