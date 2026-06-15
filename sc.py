import upnpclient
devices = upnpclient.discover()
for d in devices:
    print(d.friendly_name, d.location)
