"""Forms for registration, articles, newsletters and publishers."""

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Q

from .models import Article, CustomUser, Newsletter, Publisher


class BootstrapFormMixin:
    """Give every form widget Bootstrap's styling classes."""

    def __init__(self, *args, **kwargs):
        """Build the form, then add a CSS class to each widget."""
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.RadioSelect, forms.CheckboxInput)):
                continue
            if isinstance(widget, forms.Select):
                widget.attrs.setdefault('class', 'form-select')
            else:
                widget.attrs.setdefault('class', 'form-control')


class RegistrationForm(BootstrapFormMixin, UserCreationForm):
    """
    Sign-up form for new users.

    Asks for a username, email address, role and password. Saving the user
    puts them in the group for their role (see CustomUser.save).
    """

    email = forms.EmailField(
        required=True,
        help_text='Used for password resets and article notifications.',
    )
    role = forms.ChoiceField(
        choices=CustomUser.ROLE_CHOICES,
        initial='reader',
        widget=forms.RadioSelect,
        help_text='Readers follow content, journalists write it and '
        'editors approve it.',
    )

    class Meta(UserCreationForm.Meta):
        """Model and fields used by the registration form."""

        model = CustomUser
        fields = ('username', 'email', 'role')

    def clean_email(self):
        """Reject an email address that is already used by another account."""
        email = self.cleaned_data['email'].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'An account with this email address already exists.'
            )
        return email


class PublisherChoiceMixin:
    """
    Limit a form's publisher field to what the author may choose.

    Journalists choose from the publishers they write for, or leave the
    field empty to publish independently. The item's current publisher
    stays available, so editing never moves it by accident.
    """

    def __init__(self, *args, author=None, **kwargs):
        """Limit the publisher choices to the author's publishers."""
        super().__init__(*args, **kwargs)
        field = self.fields['publisher']
        if author is not None and author.is_journalist:
            field.queryset = Publisher.objects.filter(
                Q(journalists=author) | Q(pk=self.instance.publisher_id)
            ).distinct()
            if not field.queryset.exists():
                field.help_text = (
                    'No editor has assigned you to a publisher yet, so this '
                    'will be independent work.'
                )
        field.required = False
        field.empty_label = 'Independent (no publisher)'


class ArticleForm(PublisherChoiceMixin, BootstrapFormMixin, forms.ModelForm):
    """Form for writing or editing an article."""

    class Meta:
        """Model and fields used by the article form."""

        model = Article
        fields = ['title', 'content', 'publisher']
        widgets = {'content': forms.Textarea(attrs={'rows': 12})}


class NewsletterForm(
    PublisherChoiceMixin, BootstrapFormMixin, forms.ModelForm
):
    """Form for writing or editing a newsletter."""

    class Meta:
        """Model and fields used by the newsletter form."""

        model = Newsletter
        fields = ['title', 'content', 'publisher']
        widgets = {'content': forms.Textarea(attrs={'rows': 10})}


class PublisherStaffForm(BootstrapFormMixin, forms.ModelForm):
    """Form for assigning editors and journalists to a publisher."""

    class Meta:
        """Model and fields used by the staff form."""

        model = Publisher
        fields = ['editors', 'journalists']
        widgets = {
            'editors': forms.CheckboxSelectMultiple,
            'journalists': forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        """Explain an empty list of journalists."""
        super().__init__(*args, **kwargs)
        journalists = self.fields['journalists']
        if journalists.queryset.exists():
            journalists.help_text = (
                'They can submit articles and newsletters for this publisher.'
            )
        else:
            journalists.help_text = (
                'No journalists have registered yet. You can assign them '
                'later.'
            )

    def clean_editors(self):
        """Require an editor, because editors oversee every publisher."""
        editors = self.cleaned_data['editors']
        if not editors:
            raise forms.ValidationError('Choose at least one editor.')
        return editors


class PublisherForm(PublisherStaffForm):
    """Form for creating a publisher and assigning its first staff."""

    class Meta(PublisherStaffForm.Meta):
        """Add the name to the staff fields."""

        fields = ['name', 'editors', 'journalists']

    def clean_name(self):
        """Reject a publisher name that already exists (case-insensitive)."""
        name = self.cleaned_data['name'].strip()
        if Publisher.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError(
                'A publisher with this name already exists.'
            )
        return name
