from django import forms
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from courses.models import Enrollment
from .forms import CreatorProfileForm, SignUpForm, TestimonialForm, UserProfileForm
from .models import CreatorProfile, Testimonial, User


class EmailAuthenticationForm(forms.Form):
    """Login with email + password (users don't have usernames)."""

    email = forms.EmailField(widget=forms.EmailInput(attrs={"autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput, strip=False)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault(
                "class",
                "w-full rounded-lg border border-gray-300 px-3 py-2 text-sm "
                "outline-none focus:border-brand focus:ring-1 focus:ring-brand",
            )

    def clean(self):
        data = super().clean()
        self.user_cache = authenticate(
            request=self.request,
            username=data.get("email"),
            password=data.get("password"),
        )
        if self.user_cache is None:
            raise forms.ValidationError("Invalid email or password.")
        data["user"] = self.user_cache
        return data

    def get_user(self):
        return getattr(self, "user_cache", None)


def signup(request):
    if request.user.is_authenticated:
        return redirect(_next_url(request) or _post_login_url(request.user))

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            messages.success(
                request, f"Akwaaba! Welcome to the school, {user.full_name or user.email}!"
            )
            return redirect(_next_url(request) or _post_login_url(user))
    else:
        form = SignUpForm()
    return render(request, "accounts/signup.html", {"form": form})


def _next_url(request):
    """A ?next= destination (course page etc.) after logging in / signing up."""
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    return candidate if candidate.startswith("/") and not candidate.startswith("//") else ""


def user_login(request):
    if request.user.is_authenticated:
        return redirect(_next_url(request) or _post_login_url(request.user))
    if request.method == "POST":
        form = EmailAuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            auth_login(request, user)
            return redirect(_next_url(request) or _post_login_url(user))
    else:
        form = EmailAuthenticationForm()
    return render(request, "accounts/login.html", {"form": form})


def _post_login_url(user):
    if user.is_creator:
        return reverse("courses:dashboard")
    return reverse("accounts:my_learning")


@login_required
def my_learning(request):
    """Courses the current student is enrolled in, grouped by progress."""
    enrollments = (
        Enrollment.objects.filter(user=request.user, is_active=True)
        .select_related("course", "course__creator")
        .order_by("-created")
    )
    return render(request, "accounts/my_learning.html", {"enrollments": enrollments})


@login_required
@require_POST
def become_creator(request):
    """One-click upgrade: a student opens a creator account.

    Keeps all their enrollments and profile — only the role changes and a
    (blank) CreatorProfile is created so the studio works immediately.
    """
    user = request.user
    if not user.is_creator:
        user.role = User.Role.CREATOR
        user.save(update_fields=["role"])
        CreatorProfile.objects.get_or_create(user=user)
        messages.success(
            request,
            "You're now a creator! Set up your profile, then publish your first course in Creator Studio.",
        )
    return redirect("courses:dashboard")


@login_required
def profile_edit(request):
    user = request.user
    creator_profile = getattr(user, "creator_profile", None)

    if request.method == "POST":
        user_form = UserProfileForm(request.POST, request.FILES, instance=user)
        creator_form = (
            CreatorProfileForm(request.POST, instance=creator_profile)
            if user.is_creator and creator_profile
            else None
        )

        if user_form.is_valid() and (creator_form is None or creator_form.is_valid()):
            user_form.save()
            if creator_form:
                creator_form.save()
            messages.success(request, "Your profile has been updated successfully.")
            return redirect("accounts:my_learning")
    else:
        user_form = UserProfileForm(instance=user)
        creator_form = (
            CreatorProfileForm(instance=creator_profile)
            if user.is_creator and creator_profile
            else None
        )

    context = {
        "user_form": user_form,
        "creator_form": creator_form,
        # Creators get the Studio sidebar; learners keep the marketplace chrome.
        "layout": "creator/base.html" if user.is_creator else "base.html",
    }
    return render(request, "accounts/profile_edit.html", context)


@login_required
def testimonial(request):
    """Submit or update a testimonial for the landing page.

    One per user: pending/approved testimonials are shown read-only (with a
    note that they're being reviewed / live); rejected ones can be edited and
    resubmitted for another review.
    """
    existing = getattr(request.user, "testimonial", None)
    editable = existing is None or existing.status == Testimonial.Status.REJECTED

    if request.method == "POST":
        if not editable:
            messages.info(
                request,
                "Your testimonial is awaiting review. You can edit it once it has been reviewed."
                if existing.status == Testimonial.Status.PENDING
                else "Your testimonial is live on the landing page.",
            )
            return redirect("accounts:testimonial")
        form = TestimonialForm(request.POST, instance=existing)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.user = request.user
            obj.status = Testimonial.Status.PENDING
            obj.staff_note = ""
            obj.save()
            messages.success(
                request, "Thank you! Your testimonial was submitted and will appear after review."
            )
            return redirect("accounts:testimonial")
    else:
        form = TestimonialForm(instance=existing)

    return render(
        request,
        "accounts/testimonial.html",
        {
            "form": form,
            "testimonial": existing,
            "editable": editable,
            "layout": "creator/base.html" if request.user.is_creator else "base.html",
        },
    )


def creator_public(request, username):
    """Landing page for a creator's school in the marketplace."""
    creator = get_object_or_404(User, email=username, role=User.Role.CREATOR)
    from courses.models import Course

    courses = creator.courses.filter(status=Course.Status.PUBLISHED)
    return render(
        request,
        "accounts/creator_public.html",
        {"creator": creator, "courses": courses},
    )
