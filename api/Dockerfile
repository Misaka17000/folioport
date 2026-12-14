FROM composer:2.11.3@sha256:7300b1d7254fa3d1db0d6b30f006f7898fc768f28db6720607cb66e59566032f AS composer
FROM php:8.4.28-apache@sha256:95c1a1dfaaffef4bcfee563838c50620457a3c00196c4bf5ddb66934d707fea2 AS runtime
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get update && apt-get install -y --no-install-recommends libicu-dev unzip \
 && rm -rf /var/lib/apt/lists/* \
 && docker-php-ext-install -j6 intl mysqli bcmath \
 && pecl install redis-6.3.0 && docker-php-ext-enable redis \
 && a2enmod rewrite headers
FROM runtime AS dependencies
COPY --from=composer /usr/bin/composer /usr/local/bin/composer
WORKDIR /build
ADD .build/dataserver.tar ./
RUN COMPOSER_ALLOW_SUPERUSER=1 composer install --prefer-dist --no-dev --no-plugins --no-scripts --no-interaction --no-progress

WORKDIR /notes
COPY api/notes/composer.* ./
RUN COMPOSER_ALLOW_SUPERUSER=1 composer install --prefer-dist --no-dev --no-plugins --no-scripts --no-interaction --no-progress

FROM runtime
WORKDIR /opt/folioport/server
COPY --from=dependencies /build/ ./
COPY --from=dependencies /notes/ /opt/folioport/notes/
COPY api/adapt.php api/LocalFiles.php api/LocalNotes.php api/NoteStyle.php api/LocalFullText.php /opt/folioport/
COPY api/transfer.php ./htdocs/transfer.php
RUN php -d short_open_tag=1 /opt/folioport/adapt.php \
 && mkdir -p /var/lib/folioport && chown www-data:www-data /var/lib/folioport \
 && for src in model/Storage.inc.php controllers/ItemsController.php model/FullText.inc.php model/Notes.inc.php; do php -d short_open_tag=1 -l "$src" || exit 1; done
ADD .build/zend.tar /opt/folioport/zf/
ADD .build/schema.tar ./htdocs/zotero-schema/
COPY .build/version /opt/folioport/schema-version
COPY api/php.ini /usr/local/etc/php/conf.d/folioport.ini
COPY api/site.conf /etc/apache2/sites-available/000-default.conf
COPY api/config.inc.php api/dbconnect.inc.php ./include/config/
COPY api/bootstrap.php api/account.php /opt/folioport/
COPY api/login.php ./htdocs/login.php
RUN mkdir -p tmp/cache && chown -R www-data:www-data tmp \
 && gzip -kn htdocs/zotero-schema/schema.json \
 && for src in /opt/folioport/*.php htdocs/login.php htdocs/transfer.php include/config/config.inc.php include/config/dbconnect.inc.php; do php -l "$src" || exit 1; done
CMD ["sh", "-ec", "php /opt/folioport/bootstrap.php && exec apache2-foreground"]
